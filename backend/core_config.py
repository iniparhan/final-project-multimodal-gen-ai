from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    groq_api_key: str = ""
    groq_base_url: str = "https://api.groq.com/openai/v1"
    database_url: str = "sqlite:///./rag_assistant.db"
    embedding_model: str = "local-hashing"
    llm_model: str = "llama-3.3-70b-versatile"
    vector_top_k: int = 4
    chunk_size: int = 900
    chunk_overlap: int = 160
    max_upload_mb: int = 20
    allow_local_fallback: bool = True

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


@lru_cache
def get_settings() -> Settings:
    return Settings()
