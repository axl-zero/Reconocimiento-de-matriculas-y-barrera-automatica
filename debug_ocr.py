import cv2
import easyocr
import ssl
import sys
import ocr

ssl._create_default_https_context = ssl._create_unverified_context

reader = easyocr.Reader(["en"])
frame = cv2.imread("imagenes-prueba/placa-prueba-3.jpg")

if frame is None:
    print("Could not read image")
    sys.exit(1)

h, w = frame.shape[:2]
if w > 1280:
    frame = cv2.resize(frame, (1280, int(h * 1280 / w)))

print("--- SIN PREPROCESAMIENTO ---")
results = reader.readtext(frame, detail=1)
for bbox, text, conf in results:
    print(f"Detectado: '{text}' (confianza: {conf:.2f})")

print("\n--- CON PREPROCESAMIENTO ---")
proc = ocr.preprocess_for_easyocr(frame)
results2 = reader.readtext(proc, detail=1)
for bbox, text, conf in results2:
    print(f"Detectado: '{text}' (confianza: {conf:.2f})")

