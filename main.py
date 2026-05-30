"""
main.py — Orquestador Optimizado (Multithreaded)
Separa Captura, OCR y Red en hilos independientes para máxima fluidez.
"""

import cv2
import numpy as np
import time
import threading
import logging
import queue
from logger import setup_logging

# Iniciar logging antes de otros imports
setup_logging()

import config
from camera import Camera
from ocr import extract_plate, get_roi
from sheets_service import SheetsService
from validator import PlateValidator
from barrier import Barrier

logger = logging.getLogger(__name__)

class LPRSystem:
    def __init__(self):
        self.sheets = SheetsService()
        self.validator = PlateValidator(self.sheets)
        self.barrier = Barrier()
        
        # Colas para comunicación entre hilos
        self.ocr_queue = queue.Queue(maxsize=1)
        self.result_queue = queue.Queue()
        
        self.running = True
        self.last_plate = ""
        self.active_detections = []
        
        # Sensor placeholder (Simulación)
        self.vehicle_present = not config.SENSOR_MODE

    def sensor_simulator(self):
        """Hilo opcional para simular o leer un sensor físico (GPIO)."""
        while self.running:
            if config.SENSOR_MODE:
                # Aquí iría la lectura de GPIO.input(SENSOR_PIN)
                pass
            time.sleep(0.5)

    def ocr_worker(self):
        """Hilo dedicado exclusivamente al OCR (Tarea pesada)."""
        logger.info("🧵 Hilo OCR iniciado.")
        while self.running:
            try:
                frame = self.ocr_queue.get(timeout=1)
                results = extract_plate(frame)
                
                for plate, bbox in results:
                    # Validar placa (esto incluye la llamada a Sheets en SheetsService)
                    # El validador ya maneja el cooldown internamente
                    validation = self.validator.validate(plate)
                    if validation:
                        self.result_queue.put(validation)
                        if validation["autorizado"]:
                            self.barrier.open()
                        else:
                            self.barrier.deny_access()
                
                self.ocr_queue.task_done()
            except queue.Empty:
                continue
            except Exception as e:
                logger.error(f"Error en Worker OCR: {e}")

    def run(self):
        # Iniciar hilos secundarios
        threading.Thread(target=self.ocr_worker, daemon=True).start()
        threading.Thread(target=self.sensor_simulator, daemon=True).start()

        frame_count = 0
        
        with Camera() as cam:
            if not cam.is_open:
                return

            logger.info("🚀 Sistema LPR Optimizado Iniciado.")
            
            while True:
                ret, frame = cam.read_frame()
                if not ret: continue

                frame_count += 1
                
                # 1. Mostrar ROI visualmente (debug)
                h, w = frame.shape[:2]
                y1, y2, x1, x2 = config.ROI_AREA
                cv2.rectangle(frame, (int(w*x1), int(h*y1)), (int(w*x2), int(h*y2)), (255, 255, 0), 2)

                # 2. Solo enviar a OCR cada N frames Y si hay vehículo (sensor)
                if frame_count % config.OCR_FRAME_INTERVAL == 0 and self.vehicle_present:
                    if self.ocr_queue.empty():
                        self.ocr_queue.put(frame.copy())
                    self.validator.cleanup_pending() # Limpiar placas que se fueron

                # 3. Recoger resultados de validación (No bloqueante)
                try:
                    while not self.result_queue.empty():
                        res = self.result_queue.get_nowait()
                        # Solo añadir si no es una duplicación reciente del mismo estado
                        if not self.active_detections or \
                           self.active_detections[0]["placa"] != res["placa"] or \
                           self.active_detections[0]["estado"] != res["estado"]:
                            self.active_detections.insert(0, res)
                            if len(self.active_detections) > 5:
                                self.active_detections.pop()
                except queue.Empty:
                    pass

                # 4. Dibujar UI
                self.draw_ui(frame)

                if config.SHOW_WINDOW:
                    cv2.imshow(config.WINDOW_NAME, frame)
                
                key = cv2.waitKey(1) & 0xFF
                if key in (ord('q'), 27):
                    break
                elif key == ord('r'):
                    self.sheets.get_placas_autorizadas(force_refresh=True)
                elif key == ord('a'): # NUEVO: Tecla 'A' para autorizar placa pendiente
                    self.handle_manual_authorization()

        self.running = False
        cv2.destroyAllWindows()

    def handle_manual_authorization(self):
        """Autoriza la placa más reciente que esté en sala de espera."""
        # Obtenemos las placas pendientes de la sala de espera
        pending = list(self.validator._pending_approval.keys())
        if pending:
            last_pending = pending[-1] # La última placa detectada
            logger.info(f"🔘 Botón presionado: Autorizando manualmente a {last_pending}...")
            
            if self.sheets.autorizar_placa_manualmente(last_pending):
                # Limpiar de la sala de espera inmediatamente
                if last_pending in self.validator._pending_approval:
                    del self.validator._pending_approval[last_pending]
                
                # Abrir la barrera inmediatamente
                self.barrier.open()
                logger.info(f"🟢 Acceso concedido manualmente para: {last_pending}")
        else:
            logger.warning("⚠️ No hay ninguna placa en espera para autorizar.")

    def draw_ui(self, frame):
        """Dibuja información de estado sobre el frame."""
        status_color = config.COLOR_AUTHORIZED if self.sheets.is_connected else config.COLOR_DENIED
        cv2.putText(frame, f"Cloud: {'OK' if self.sheets.is_connected else 'OFF'}", (10, 30), 
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, status_color, 2)
        
        cv2.putText(frame, f"Barrier: {self.barrier.state}", (10, 60), 
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)

        # Listado de últimas placas
        y = 100
        for det in self.active_detections:
            color = config.COLOR_AUTHORIZED if det["autorizado"] else config.COLOR_DENIED
            # Si está esperando al supervisor, usamos un color naranja/amarillo
            if det.get("estado") == "ESPERANDO SUPERVISOR":
                color = (0, 165, 255) # Naranja BGR
                cv2.putText(frame, "PRESIONE [A] PARA AUTORIZAR", (10, y + 20), 
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1)

            cv2.putText(frame, f"{det['placa']} - {det['estado']}", (10, y), 
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
            y += 45 # Más espacio para el mensaje de ayuda

if __name__ == "__main__":
    app = LPRSystem()
    app.run()
