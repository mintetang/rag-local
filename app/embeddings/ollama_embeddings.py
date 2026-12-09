import requests
from app.config import settings
from app.profiling import profile_stage

class OllamaEmbeddings:
    def __init__(self, model: str | None = None):
        self.model = model or settings.embedding_model
        self.base_url = settings.ollama_base_url.rstrip("/")
        self.timeout = 180

    def embed_text(self, text: str) -> list[float]:
        """Generate an embedding for a single text."""
        with profile_stage("embedding.request_and_parse"):
            response = requests.post(
                f"{self.base_url}/api/embed",
                json={
                    "model": self.model,
                    "input": text,
                    "options": {"num_gpu": 0}
                },
                timeout=self.timeout
            )
            response.raise_for_status()
            data = response.json()
            return data["embeddings"][0]

    def embed_texts(self, texts: list[str], batch_size: int = 32) -> list[list[float]]:
        """Generate embeddings for texts in batches."""
        if not texts:
            return []

        all_embeddings = []

        for start in range(0, len(texts), batch_size):
            batch = texts[start:start + batch_size]

            response = requests.post(
                f"{self.base_url}/api/embed",
                json={
                    "model": self.model,
                    "input": batch,
                    "options": {"num_gpu": 0}
                },
                timeout=self.timeout
            )
            response.raise_for_status()
            data = response.json()
            embeddings = data["embeddings"]

            if len(embeddings) != len(batch):
                raise RuntimeError(
                    f"Expected {len(batch)} embeddings, received {len(embeddings)}"
                )

            all_embeddings.extend(embeddings)

        return all_embeddings
