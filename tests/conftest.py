import shutil
import uuid
from pathlib import Path

import pytest
from dotenv import load_dotenv
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

load_dotenv()

from app.config import settings
from app.database import init_database, Base, SessionLocal, engine, get_db
from app.services.generative_llm import generative_llm
from app.services.rag_service import RAGService
from main import app

METFORMIN_DOC = """
Metformin is a first-line medication used to treat type 2 diabetes mellitus.
Common side effects of Metformin include nausea, vomiting, stomach pain, and diarrhea.
Patients are advised to take Metformin with meals to reduce gastrointestinal discomfort.
Metformin works by decreasing glucose production in the liver.
"""

ASPIRIN_DOC = """
Aspirin (acetylsalicylic acid) is used for pain relief and cardiovascular protection.
The standard low-dose aspirin regimen for heart attack prevention is 81 milligrams daily.
Aspirin should not be given to children with viral infections due to Reye syndrome risk.
"""

LISINOPRIL_DOC = """
Lisinopril is an ACE inhibitor prescribed for hypertension and heart failure.
Common side effects include dry cough, dizziness, and elevated potassium levels.
Patients should monitor blood pressure regularly while taking Lisinopril.
"""


@pytest.fixture(autouse=True)
def test_settings(monkeypatch):
    monkeypatch.setattr(settings, "encryption_enabled", True)
    monkeypatch.setattr(settings, "encryption_key", "test-encryption-key-for-pytest-suite")
    monkeypatch.setattr(settings, "rate_limit_enabled", False)
    monkeypatch.setattr(settings, "preload_models", False)
    monkeypatch.setattr(settings, "auto_migrate", True)
    monkeypatch.setattr(settings, "use_quantized_llm", False)
    monkeypatch.setattr(settings, "enable_reranker", False)
    monkeypatch.setattr(settings, "embedding_model_name", "all-MiniLM-L6-v2")
    monkeypatch.setattr(settings, "generative_fallback_model_name", "google/flan-t5-small")


@pytest.fixture(scope="session", autouse=True)
def setup_database():
    init_database()
    yield


@pytest.fixture
def db() -> Session:
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def client(db: Session):
    def override_get_db():
        try:
            yield db
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def unique_username():
    return f"testuser_{uuid.uuid4().hex[:10]}"


@pytest.fixture
def auth_headers(client: TestClient, unique_username: str):
    email = f"{unique_username}@example.com"
    password = "TestPassword123!"

    register_response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "username": unique_username,
            "password": password,
            "full_name": "Test User",
            "is_doctor": False,
        },
    )
    assert register_response.status_code == 201
    user_id = register_response.json()["id"]

    login_response = client.post(
        "/api/v1/auth/login",
        json={"username": unique_username, "password": password},
    )
    assert login_response.status_code == 200
    token = login_response.json()["access_token"]
    return {
        "headers": {"Authorization": f"Bearer {token}"},
        "user_id": user_id,
    }


@pytest.fixture
def isolated_vector_store(tmp_path: Path, monkeypatch):
    vector_path = tmp_path / "vector_store"
    vector_path.mkdir()
    monkeypatch.setattr(settings, "vector_store_path", str(vector_path))

    service = RAGService()
    service._initialized = False
    service.vector_store = None
    service.embeddings = None
    service.qa_pipeline = None
    service.reranker = None
    generative_llm.backend = None
    generative_llm.pipeline = None
    generative_llm.model = None
    generative_llm.tokenizer = None
    service._initialize()

    monkeypatch.setattr("app.services.rag_service.rag_service", service)
    monkeypatch.setattr("app.services.conversation_service.rag_service", service)
    monkeypatch.setattr("app.services.document_service.rag_service", service)

    yield service

    if vector_path.exists():
        shutil.rmtree(vector_path, ignore_errors=True)


def index_text(
    service: RAGService,
    text: str,
    user_id: int,
    source: str,
    document_id: int | None = None,
    organization_id: int | None = None,
):
    metadata = {
        "document_id": document_id if document_id is not None else user_id,
        "filename": source,
        "user_id": user_id,
        "organization_id": organization_id,
        "source": source,
    }
    return service.add_document_to_vector_store(text, metadata)


def answer_contains_keywords(answer: str, keywords: list) -> bool:
    answer_lower = answer.lower()
    return any(keyword.lower() in answer_lower for keyword in keywords)
