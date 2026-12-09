from functools import lru_cache

from app.rag.qa import RAGQA
from app.retrieval.vector_store import VectorStore
from app.embeddings.ollama_embeddings import OllamaEmbeddings


@lru_cache
def get_rag_qa():
    return RAGQA()


@lru_cache
def get_vector_store():
    return VectorStore()


@lru_cache
def get_embeddings():
    return OllamaEmbeddings()
