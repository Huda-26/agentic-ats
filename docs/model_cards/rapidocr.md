# Model Card: rapidocr-onnxruntime

- **Task:** OCR fallback for scanned / image-only PDFs
- **Version:** 1.3 (PP-OCRv4 ONNX)
- **Licence:** Apache-2.0
- **Owner:** ATS Ingestion Team
- **Training Data Summary:** PP-OCRv4 multilingual/English text detection, orientation classifier, and recognition ONNX models.
- **Evaluation Numbers:** Character Error Rate (CER) measured against `data/ats_seed_data/texts/` on the 9 scanned seed PDFs.
- **Known Limits:**
  - Triggered only when PyMuPDF text-layer yields `< 40` non-whitespace characters.
  - Accuracy degrades under severe blur, skew > 5 degrees, or low DPI (< 100 DPI).
