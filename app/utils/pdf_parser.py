import io
import logging

logger = logging.getLogger(__name__)

MIN_TEXT_CHARS_PER_PAGE = 30


def extract_pdf_text(file_path: str) -> str:
    """Extract text from PDF using PyMuPDF with OCR fallback for scanned pages."""
    try:
        import fitz
    except ImportError as exc:
        raise ImportError(
            "pymupdf is required for PDF parsing. Install with: pip install pymupdf"
        ) from exc

    doc = fitz.open(file_path)
    page_texts: list[str] = []

    try:
        for page in doc:
            text = page.get_text("text").strip()
            if len(text) < MIN_TEXT_CHARS_PER_PAGE:
                ocr_text = _ocr_pdf_page(page)
                text = ocr_text if ocr_text.strip() else text
            page_texts.append(text)
    finally:
        doc.close()

    combined = "\n\n".join(part for part in page_texts if part)
    if not combined.strip():
        raise ValueError("No text could be extracted from PDF (including OCR fallback)")
    return combined


def _ocr_pdf_page(page) -> str:
    try:
        from PIL import Image
        import pytesseract

        pixmap = page.get_pixmap(dpi=200)
        image = Image.frombytes("RGB", [pixmap.width, pixmap.height], pixmap.samples)
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        buffer.seek(0)
        return pytesseract.image_to_string(Image.open(buffer))
    except Exception as exc:
        logger.debug("OCR fallback unavailable for PDF page: %s", exc)
        return ""
