"""
ocr.py — Módulo de OCR Optimizado para Hardware Limitado
Incluye ROI, Preprocesamiento agresivo y soporte Tesseract/EasyOCR.
"""

import re
import cv2
import numpy as np
import logging
import config
from typing import Optional, List, Tuple

logger = logging.getLogger(__name__)

# Lazy initialization
_easyocr_reader = None

def get_roi(frame: np.ndarray) -> np.ndarray:
    """Extrae la región de interés (ROI) definida en config."""
    h, w = frame.shape[:2]
    y1, y2, x1, x2 = config.ROI_AREA
    return frame[int(h*y1):int(h*y2), int(w*x1):int(w*x2)]

def preprocess_for_tesseract(image: np.ndarray) -> np.ndarray:
    """Preprocesamiento optimizado para Tesseract en RPi."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    # Resize para aumentar tamaño de caracteres si el ROI es pequeño
    gray = cv2.resize(gray, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    # Binarización simple es más rápida que adaptativa en hardware débil
    _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return thresh

def clean_plate_text(raw_text: str) -> Optional[str]:
    """Limpia y valida formato de placa usando regex."""
    if not raw_text: return None
    cleaned = re.sub(r"[^A-Z0-9]", "", raw_text.upper())
    if config.PLATE_MIN_LENGTH <= len(cleaned) <= config.PLATE_MAX_LENGTH:
        match = re.search(config.PLATE_PATTERN, cleaned)
        return match.group(0) if match else None
    return None

def extract_plate(frame: np.ndarray) -> List[Tuple[str, Optional[np.ndarray]]]:
    """Pipeline principal de OCR con ROI."""
    roi = get_roi(frame)
    results = []
    
    if config.OCR_ENGINE == "tesseract":
        processed = preprocess_for_tesseract(roi)
        try:
            import pytesseract
            pytesseract.pytesseract.tesseract_cmd = config.TESSERACT_CMD
            custom_config = f"--oem 3 --psm 7 -l {config.TESSERACT_LANG}"
            text = pytesseract.image_to_string(processed, config=custom_config).strip()
            plate = clean_plate_text(text)
            if plate: results.append((plate, None))
        except Exception as e:
            logger.error(f"Error Tesseract: {e}")

    elif config.OCR_ENGINE == "easyocr":
        global _easyocr_reader
        if _easyocr_reader is None:
            import easyocr
            _easyocr_reader = easyocr.Reader(['en'], gpu=False) # CPU para estabilidad en RPi
        
        detections = _easyocr_reader.readtext(roi)
        for (_, text, conf) in detections:
            if conf > config.EASYOCR_MIN_CONFIDENCE:
                plate = clean_plate_text(text)
                if plate: results.append((plate, None))

    return results
