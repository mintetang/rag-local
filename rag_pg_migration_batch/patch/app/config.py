from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    ollama_base_url: str = "http://localhost:11434"
    embedding_model: str = "embeddinggemma-2:740m"
    llm_model: str = "qwen3:8b"

    chunk_size: int = 1000
    chunk_overlap: int = 200
    top_k: int = 5
    min_similarity: float = 0.0
    temperature: float = 0.1
    ollama_timeout: int = 600



    pdf_dir: Path = PROJECT_ROOT / "data" / "pdfs"
    processed_dir: Path = PROJECT_ROOT / "data" / "processed"

    # PostgreSQL storage (pgvector dimension confirmed as 768)
    pg_host: str = "192.168.70.128"
    pg_port: int = 5432
    pg_database: str = "vectordb"
    pg_user: str = "rag_local_app"
    pg_password: str = ""
    pg_schema: str = "rag_local"

settings = Settings()
