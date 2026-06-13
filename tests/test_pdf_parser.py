from unittest.mock import MagicMock, patch

from app.utils.pdf_parser import extract_pdf_text


def test_extract_pdf_text_uses_ocr_for_sparse_pages(tmp_path):
    fake_doc = MagicMock()
    page_sparse = MagicMock()
    page_sparse.get_text.return_value = "  "
    page_rich = MagicMock()
    page_rich.get_text.return_value = "Metformin is used for type 2 diabetes."

    fake_doc.__iter__.return_value = iter([page_sparse, page_rich])
    fake_doc.close = MagicMock()

    with patch("fitz.open", return_value=fake_doc):
        with patch("app.utils.pdf_parser._ocr_pdf_page", return_value="OCR extracted text"):
            text = extract_pdf_text(str(tmp_path / "sample.pdf"))

    assert "Metformin" in text
    assert "OCR extracted text" in text
