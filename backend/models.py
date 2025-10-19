# models.py
from pydantic import BaseModel, Field
from typing import List, Optional, Any, Dict
from datetime import datetime
import uuid


class MCQBase(BaseModel):
    question: str
    options: List[str]
    answer: str
    explanation: str


class MCQCreate(MCQBase):
    """Content-only model produced by the AI. No id or server metadata."""
    pass


class MCQUpdate(BaseModel):
    """Partial update model for editing an existing MCQ."""
    question: Optional[str] = None
    options: Optional[List[str]] = None
    answer: Optional[str] = None
    explanation: Optional[str] = None
    # Optional optimistic concurrency control
    expected_version: Optional[int] = None


class MCQInDB(MCQBase):
    """Stored representation with server-managed metadata."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    version: int = 1
    # Optional history/audit trail: list of previous versions (snapshot + metadata)
    history: Optional[List[Dict[str, Any]]] = None
    # Optional actor who edited it last
    last_edited_by: Optional[str] = None


class MCQCreateList(BaseModel):
    mcqs: List[MCQCreate]


class MCQResponseList(BaseModel):
    mcqs: List[MCQInDB]
