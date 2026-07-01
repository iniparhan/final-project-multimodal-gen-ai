from dataclasses import dataclass


@dataclass
class Document:
    id: str
    filename: str
    raw_text: str
    summary: str
    created_at: float
