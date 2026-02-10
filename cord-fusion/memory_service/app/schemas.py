from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class IngestRequest(BaseModel):
    user_id: str = Field(..., min_length=1)
    text: str = Field(..., min_length=1)
    source: Optional[str] = None
    timestamp: Optional[str] = None


class IngestResponse(BaseModel):
    status: str
    user_id: str
    event_id: str
    profile: Dict[str, Any]
    semantic_facts: List[str]
    chunks_indexed: int


class SearchRequest(BaseModel):
    user_id: str = Field(..., min_length=1)
    query: str = Field(..., min_length=1)
    k: Optional[int] = None


class MemorySnippet(BaseModel):
    text: str
    metadata: Dict[str, Any]
    distance: Optional[float] = None


class SearchResponse(BaseModel):
    results: List[MemorySnippet]


class ProfileResponse(BaseModel):
    user_id: str
    profile: Dict[str, Any]


class UpdateProfileRequest(BaseModel):
    user_id: str
    profile_patch: Dict[str, Any]


class DeleteUserRequest(BaseModel):
    user_id: str = Field(..., min_length=1)


class DeleteUserResponse(BaseModel):
    status: str
    user_id: str
    deleted_counts: Dict[str, int]
    vector_deleted: bool


class SummaryItem(BaseModel):
    period_key: str
    range_start: str
    range_end: str
    summary_text: str
    created_at: str


class SummariesResponse(BaseModel):
    user_id: str
    summaries: List[SummaryItem]
