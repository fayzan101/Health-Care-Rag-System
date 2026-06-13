import pytest
from fastapi import HTTPException

from tests.conftest import METFORMIN_DOC, answer_contains_keywords, index_text


def test_file_magic_validation_rejects_mismatch():
    from app.utils.file_validation import validate_upload_content

    pdf_bytes = b"%PDF-1.4 fake content"
    with pytest.raises(HTTPException):
        validate_upload_content(pdf_bytes, "png")


def test_file_magic_validation_accepts_pdf():
    from app.utils.file_validation import validate_upload_content

    pdf_bytes = b"%PDF-1.4 sample"
    assert validate_upload_content(pdf_bytes, "pdf") == "pdf"


def test_encryption_roundtrip():
    from app.security.encryption import decrypt_text, encrypt_text

    original = "Patient has type 2 diabetes and takes Metformin daily."
    encrypted = encrypt_text(original)
    assert encrypted != original
    assert decrypt_text(encrypted) == original


def test_vector_delete_removes_embeddings(isolated_vector_store):
    user_id = 881001
    document_id = 501
    metadata = {
        "document_id": document_id,
        "filename": "delete_test.txt",
        "user_id": user_id,
        "source": "delete_test.txt",
    }
    chunk_ids, _ = isolated_vector_store.add_document_to_vector_store(
        METFORMIN_DOC, metadata
    )

    before = isolated_vector_store.search_similar_chunks(
        "Metformin side effects", user_id=user_id
    )
    assert len(before) > 0

    removed = isolated_vector_store.remove_document_vectors(
        document_id=document_id,
        user_id=user_id,
        chunk_ids=chunk_ids,
    )
    assert removed == len(chunk_ids)

    after = isolated_vector_store.search_similar_chunks(
        "Metformin side effects", user_id=user_id
    )
    assert len(after) == 0


def test_conversation_context_improves_followup(isolated_vector_store):
    user_id = 881002
    index_text(
        isolated_vector_store,
        METFORMIN_DOC,
        user_id=user_id,
        source="metformin.txt",
        document_id=601,
    )

    first = isolated_vector_store.process_question(
        "What medication treats type 2 diabetes?",
        user_id=user_id,
    )
    assert "metformin" in first["answer"].lower()

    followup = isolated_vector_store.process_question(
        "What are its side effects?",
        user_id=user_id,
        conversation_history=[
            {"role": "user", "content": "What medication treats type 2 diabetes?"},
            {"role": "assistant", "content": first["answer"]},
        ],
    )
    answer = followup["answer"].lower()
    assert any(word in answer for word in ["nausea", "diarrhea", "vomiting"])


def test_health_check_reports_components(client):
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert "database" in body
    assert "models" in body
    assert "compliance" in body
    assert body["compliance"]["encryption_enabled"] is True
