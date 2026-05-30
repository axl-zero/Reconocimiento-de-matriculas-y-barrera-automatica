import cv2
import numpy as np
import ocr
import config

def test_on_image(image_path, output_path="resultado_test.jpg"):
    print(f"Cargando imagen: {image_path}")
    frame = cv2.imread(image_path)
    
    if frame is None:
        print("Error: No se pudo cargar la imagen. Verifica la ruta.")
        return

    # Redimensionar si la imagen es muy grande (opcional, para que el OCR trabaje mejor/más rápido)
    h, w = frame.shape[:2]
    max_w = 1280
    if w > max_w:
        ratio = max_w / w
        frame = cv2.resize(frame, (max_w, int(h * ratio)))

    print("Analizando imagen...")
    results = ocr.extract_plate_from_frame(frame)
    
    if results:
        print(f"Exito! {len(results)} matricula(s) detectada(s).")
        for plate, bbox in results:
            print(f" -> Matricula: {plate}")
            
            # Dibujar bbox si está disponible
            if bbox is not None:
                pts = np.array(bbox, dtype=np.int32)
                cv2.polylines(frame, [pts], isClosed=True, color=config.COLOR_PLATE_BOX, thickness=3)
                
                # Etiqueta
                top_left = pts.min(axis=0)
                cv2.putText(frame, plate, (top_left[0], top_left[1] - 10),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.9, config.COLOR_PLATE_BOX, 2)
            
    else:
        print("Advertencia: No se pudo detectar ninguna matricula en la imagen.")
        
    # Guardar resultado
    cv2.imwrite(output_path, frame)
    print(f"Imagen con resultado guardada en: {output_path}")

if __name__ == "__main__":
    # Ruta a tu imagen de prueba
    #imagen = "imagenes-prueba/placa-prueba-2.jpg"
    #imagen = "imagenes-prueba/placa-amarilla.jpg"
    #imagen = "imagenes-prueba/placa-prueba-3.jpg"
    #imagen = "imagenes-prueba/placa-prueba-04.jpg"
    imagen = "imagenes-prueba/placa-prueba-5.jpg"
    test_on_image(imagen)
