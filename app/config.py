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
    llm_model: str = "qwen3:4b-instruct"

    chunk_size: int = 1000
    chunk_overlap: int = 200
    top_k: int = 5
    summary_top_k: int = 15
    min_similarity: float = 0.0
    answer_min_similarity: float = 0.35  # Phase 7.1 evidence gate; tune during evaluation
    temperature: float = 0.1
    ollama_timeout: int = 600
    conversation_history_max_messages: int = 12
    conversation_history_max_chars: int = 12000

    pdf_dir: Path = PROJECT_ROOT / "data" / "pdfs"
    docx_dir: Path = PROJECT_ROOT / "data" / "docx"
    text_dir: Path = PROJECT_ROOT / "data" / "text"
    docx_temp_dir: Path = PROJECT_ROOT / "data" / "temp" / "docx_conversion"
    processed_dir: Path = PROJECT_ROOT / "data" / "processed"

    # Optional full path to soffice.exe. If unset, ingestion searches PATH and
    # the standard Windows LibreOffice installation locations.
    libreoffice_path: str | None = None
    docx_conversion_timeout_seconds: int = 180

    # PostgreSQL storage (pgvector dimension confirmed as 768)
    pg_host: str = "192.168.70.128"
    pg_port: int = 5432
    pg_database: str = "vectordb"
    pg_user: str = "rag_local_app"
    pg_password: str = ""
    pg_schema: str = "rag_local"


settings = Settings()
