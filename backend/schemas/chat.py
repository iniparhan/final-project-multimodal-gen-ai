from pydantic import BaseModel


class SourceSchema(BaseModel):
    document_id: str
    filename: str
    page: int
    chunk_index: int
    quote: str
    score: float


class ChatResponse(BaseModel):
    document_id: str
    question: str
    answer: str
    sources: list[SourceSchema]
    latency_ms: int
