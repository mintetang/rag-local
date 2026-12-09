from pydantic import BaseModel, Field
from uuid import UUID
from typing import Literal

class AskRequest(BaseModel):
    question: str = Field(..., min_length=1)
    top_k: int | None = Field(default=None, ge=1, le=50)
    source: str | None = None
    min_similarity: float = Field(default=0.0, ge=0.0, le=1.0)
    conversation_id: UUID | None = None

class RetrieveRequest(BaseModel):
    query: str = Field(..., min_length=1)
    top_k: int | None = Field(default=None, ge=1, le=50)
    source: str | None = None
    min_similarity: float = Field(default=0.0, ge=0.0, le=1.0)


class UnifiedRetrieveRequest(RetrieveRequest):
    strategy: Literal["auto", "hybrid", "semantic", "exact"] = "auto"

class ConversationCreate(BaseModel):
    title: str = "New chat"

class ConversationRename(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)

class HealthResponse(BaseModel):
    status: str
    chunks: int | None = None


class CategoryCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)


class CategoryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)


class DocumentCategoryUpdate(BaseModel):
    category_id: int = Field(..., gt=0)


class DocumentRename(BaseModel):
    new_filename: str = Field(..., min_length=1, max_length=255)
