from fastapi import APIRouter, Form, HTTPException

from services.rag_service import RagService


router = APIRouter(prefix="/api", tags=["chat"])
rag_service = RagService()


@router.post("/chat")
async def chat(document_id: str = Form(...), question: str = Form(...)) -> dict:
    try:
        return rag_service.ask(document_id, question)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
