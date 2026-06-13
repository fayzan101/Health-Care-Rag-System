from pydantic_settings import BaseSettings
from typing import List
import os


class Settings(BaseSettings):
    database_url: str = (
        "postgresql+psycopg2://postgres:postgres@localhost:5432/healthcare_rag_system"
    )

    secret_key: str = "your-secret-key-here-change-in-production"
    encryption_key: str = "change-me-encryption-key-32-chars-min"
    encryption_enabled: bool = True
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 30

    embedding_model_name: str = "BAAI/bge-small-en-v1.5"
    normalize_embeddings: bool = True
    qa_model_name: str = "distilbert-base-uncased-distilled-squad"
    generative_model_name: str = "Qwen/Qwen2.5-7B-Instruct"
    generative_fallback_model_name: str = "google/flan-t5-small"
    use_quantized_llm: bool = True
    llm_load_in_4bit: bool = True
    llm_device: str = "auto"
    chunk_size: int = 1500
    chunk_overlap: int = 300
    qa_confidence_threshold: float = 0.05
    generative_max_tokens: int = 256
    conversation_history_limit: int = 6

    enable_reranker: bool = True
    reranker_model_name: str = "BAAI/bge-reranker-base"
    retrieval_candidate_count: int = 20
    rerank_top_k: int = 5

    host: str = "0.0.0.0"
    port: int = 8000
    debug: bool = True

    allowed_origins: List[str] = ["http://localhost:3000", "http://localhost:8080"]

    upload_dir: str = "./uploads"
    max_file_size: int = 10 * 1024 * 1024
    vector_store_path: str = "./vector_store"

    rate_limit_enabled: bool = True
    rate_limit_requests: int = 60
    rate_limit_window_seconds: int = 60

    auto_migrate: bool = True
    preload_models: bool = True

    class Config:
        env_file = ".env"
        case_sensitive = False


settings = Settings()

os.makedirs(settings.upload_dir, exist_ok=True)
os.makedirs(settings.vector_store_path, exist_ok=True)
