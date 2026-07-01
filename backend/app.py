import logging

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from core_config import get_settings
from services.rag_service import RagService


logger = logging.getLogger(__name__)
settings = get_settings()
rag_service = RagService()

app = FastAPI(
    title="AI Assistant untuk Tanya Jawab Dokumen Kampus Berbasis RAG",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/api/documents")
def list_documents() -> dict:
    try:
        return {"documents": rag_service.list_documents()}
    except Exception as exc:
        logger.exception("Failed to list documents")
        raise HTTPException(status_code=500, detail=f"Gagal mengambil daftar dokumen: {exc}") from exc


@app.post("/api/documents/upload")
async def upload_document(file: UploadFile = File(...)) -> dict:
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Format file harus PDF.")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="File PDF kosong.")

    max_bytes = settings.max_upload_mb * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=400,
            detail=f"Ukuran file maksimal {settings.max_upload_mb} MB.",
        )

    try:
        logger.info("Processing uploaded PDF: %s (%s bytes)", file.filename, len(content))
        return rag_service.upload_pdf(content, file.filename)
    except ValueError as exc:
        logger.exception("Uploaded PDF is invalid: %s", file.filename)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        logger.exception("Runtime error while processing uploaded PDF: %s", file.filename)
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Unexpected error while processing uploaded PDF: %s", file.filename)
        raise HTTPException(status_code=500, detail=f"Gagal memproses PDF: {exc}") from exc


@app.post("/api/chat")
async def chat(document_id: str = Form(...), question: str = Form(...)) -> dict:
    try:
        return rag_service.ask(document_id, question)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/documents/{document_id}/summary")
def summary(document_id: str) -> dict:
    try:
        return rag_service.get_summary(document_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/conversations/{document_id}")
def conversations(document_id: str) -> dict:
    try:
        return {"conversations": rag_service.get_conversations(document_id)}
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
