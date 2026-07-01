from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import fitz

try:
    from openai import OpenAI
except ImportError:  # pragma: no cover - handled at runtime
    OpenAI = None

from core_config import get_settings


REFUSAL_TEXT = "Informasi tersebut tidak ditemukan pada dokumen yang di-upload."
DB_PATH = Path(__file__).resolve().parents[1] / "rag_assistant.db"


@dataclass
class Source:
    document_id: str
    filename: str
    page: int
    chunk_index: int
    text: str
    score: float


class RagService:
    def __init__(self) -> None:
        self.settings = get_settings()
        self.llm_client = (
            OpenAI(
                api_key=self.settings.groq_api_key,
                base_url=self.settings.groq_base_url,
            )
            if OpenAI and self.settings.groq_api_key
            else None
        )
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS documents (
                    id TEXT PRIMARY KEY,
                    filename TEXT NOT NULL,
                    raw_text TEXT NOT NULL,
                    summary TEXT,
                    created_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS chunks (
                    id TEXT PRIMARY KEY,
                    document_id TEXT NOT NULL,
                    chunk_index INTEGER NOT NULL,
                    page INTEGER NOT NULL,
                    text TEXT NOT NULL,
                    embedding TEXT NOT NULL,
                    FOREIGN KEY(document_id) REFERENCES documents(id)
                );

                CREATE TABLE IF NOT EXISTS conversations (
                    id TEXT PRIMARY KEY,
                    document_id TEXT NOT NULL,
                    question TEXT NOT NULL,
                    answer TEXT NOT NULL,
                    sources TEXT NOT NULL,
                    latency_ms INTEGER NOT NULL,
                    created_at REAL NOT NULL,
                    FOREIGN KEY(document_id) REFERENCES documents(id)
                );
                """
            )

    def upload_pdf(self, file_bytes: bytes, filename: str) -> dict:
        pages = self._extract_pdf_pages(file_bytes)
        if not pages:
            raise ValueError("PDF tidak berisi teks yang bisa diproses.")

        page_texts = [(page, self._preprocess(text)) for page, text in pages]
        page_texts = [(page, text) for page, text in page_texts if text]
        if not page_texts:
            raise ValueError("Teks PDF kosong setelah preprocessing.")

        document_id = str(uuid.uuid4())
        raw_text = "\n\n".join(f"[Halaman {page}]\n{text}" for page, text in page_texts)
        chunks = self._chunk_pages(page_texts)
        if not chunks:
            raise ValueError("Dokumen terlalu pendek untuk dibuat chunk.")

        summary = self._make_summary(raw_text)
        now = time.time()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO documents (id, filename, raw_text, summary, created_at) VALUES (?, ?, ?, ?, ?)",
                (document_id, filename, raw_text, summary, now),
            )
            for index, (page, text) in enumerate(chunks, start=1):
                embedding = self._embed(text)
                conn.execute(
                    """
                    INSERT INTO chunks (id, document_id, chunk_index, page, text, embedding)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(uuid.uuid4()),
                        document_id,
                        index,
                        page,
                        text,
                        json.dumps(embedding),
                    ),
                )

        return {
            "document_id": document_id,
            "filename": filename,
            "chunks": len(chunks),
            "summary": summary,
        }

    def ask(self, document_id: str, question: str) -> dict:
        started = time.perf_counter()
        question = question.strip()
        if not question:
            raise ValueError("Pertanyaan tidak boleh kosong.")

        document = self.get_document(document_id)
        sources = self._retrieve(document_id, question)
        if not sources or sources[0].score < 0.12:
            answer = REFUSAL_TEXT
            selected_sources: list[Source] = []
        else:
            answer = self._generate_answer(question, sources)
            selected_sources = sources

        latency_ms = int((time.perf_counter() - started) * 1000)
        payload_sources = [self._source_to_dict(source) for source in selected_sources]
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO conversations (id, document_id, question, answer, sources, latency_ms, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()),
                    document_id,
                    question,
                    answer,
                    json.dumps(payload_sources),
                    latency_ms,
                    time.time(),
                ),
            )

        return {
            "document_id": document["id"],
            "question": question,
            "answer": answer,
            "sources": payload_sources,
            "latency_ms": latency_ms,
        }

    def get_summary(self, document_id: str) -> dict:
        document = self.get_document(document_id)
        return {
            "document_id": document["id"],
            "filename": document["filename"],
            "summary": document["summary"] or self._make_summary(document["raw_text"]),
        }

    def get_conversations(self, document_id: str) -> list[dict]:
        self.get_document(document_id)
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT question, answer, sources, latency_ms, created_at
                FROM conversations
                WHERE document_id = ?
                ORDER BY created_at ASC
                """,
                (document_id,),
            ).fetchall()
        return [
            {
                "question": row["question"],
                "answer": row["answer"],
                "sources": json.loads(row["sources"]),
                "latency_ms": row["latency_ms"],
                "created_at": row["created_at"],
            }
            for row in rows
        ]

    def list_documents(self) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT d.id, d.filename, d.summary, d.created_at, COUNT(c.id) AS chunks
                FROM documents d
                LEFT JOIN chunks c ON c.document_id = d.id
                GROUP BY d.id
                ORDER BY d.created_at DESC
                """
            ).fetchall()
        return [dict(row) for row in rows]

    def get_document(self, document_id: str) -> sqlite3.Row:
        with self._connect() as conn:
            document = conn.execute(
                "SELECT * FROM documents WHERE id = ?",
                (document_id,),
            ).fetchone()
        if not document:
            raise LookupError("Dokumen tidak ditemukan.")
        return document

    def _extract_pdf_pages(self, file_bytes: bytes) -> list[tuple[int, str]]:
        try:
            with fitz.open(stream=file_bytes, filetype="pdf") as doc:
                return [
                    (page_number + 1, page.get_text("text"))
                    for page_number, page in enumerate(doc)
                ]
        except Exception as exc:  # noqa: BLE001
            raise ValueError("PDF gagal dibaca. Pastikan file tidak rusak atau terenkripsi.") from exc

    def _preprocess(self, text: str) -> str:
        text = text.replace("\x00", " ")
        text = re.sub(r"[ \t]+", " ", text)
        text = re.sub(r"\n{3,}", "\n\n", text)
        text = re.sub(r" *\n *", "\n", text)
        return text.strip()

    def _chunk_pages(self, pages: Iterable[tuple[int, str]]) -> list[tuple[int, str]]:
        chunk_size = max(300, self.settings.chunk_size)
        overlap = min(max(0, self.settings.chunk_overlap), chunk_size // 2)
        chunks: list[tuple[int, str]] = []
        for page, text in pages:
            start = 0
            while start < len(text):
                end = min(len(text), start + chunk_size)
                chunk = text[start:end].strip()
                if len(chunk) > 80:
                    chunks.append((page, chunk))
                if end == len(text):
                    break
                start = max(0, end - overlap)
        return chunks

    def _embed(self, text: str) -> list[float]:
        if not self.settings.allow_local_fallback:
            raise RuntimeError(
                "Embedding lokal dimatikan. Groq tidak menyediakan endpoint embedding OpenAI "
                "untuk konfigurasi ini."
            )

        vector = [0.0] * 256
        for token in re.findall(r"\w+", text.lower()):
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            index = int.from_bytes(digest[:2], "big") % len(vector)
            vector[index] += 1.0
        norm = math.sqrt(sum(value * value for value in vector)) or 1.0
        return [value / norm for value in vector]

    def _retrieve(self, document_id: str, question: str) -> list[Source]:
        query_embedding = self._embed(question)
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT c.document_id, d.filename, c.chunk_index, c.page, c.text, c.embedding
                FROM chunks c
                JOIN documents d ON d.id = c.document_id
                WHERE c.document_id = ?
                """,
                (document_id,),
            ).fetchall()

        scored = []
        for row in rows:
            embedding = json.loads(row["embedding"])
            scored.append(
                Source(
                    document_id=row["document_id"],
                    filename=row["filename"],
                    page=row["page"],
                    chunk_index=row["chunk_index"],
                    text=row["text"],
                    score=self._cosine(query_embedding, embedding),
                )
            )
        return sorted(scored, key=lambda source: source.score, reverse=True)[: self.settings.vector_top_k]

    def _cosine(self, left: list[float], right: list[float]) -> float:
        return sum(a * b for a, b in zip(left, right))

    def _generate_answer(self, question: str, sources: list[Source]) -> str:
        context = "\n\n".join(
            f"Sumber {index} - Halaman {source.page}, chunk {source.chunk_index}:\n{source.text}"
            for index, source in enumerate(sources, start=1)
        )
        if self.llm_client:
            response = self.llm_client.chat.completions.create(
                model=self.settings.llm_model,
                temperature=0,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "Kamu adalah AI Assistant untuk menjawab pertanyaan berdasarkan dokumen kampus "
                            "yang di-upload user. Jawab hanya berdasarkan konteks dokumen. Jangan memakai "
                            "pengetahuan umum di luar dokumen. Jika jawaban tidak tersedia, jawab persis: "
                            f"{REFUSAL_TEXT}"
                        ),
                    },
                    {
                        "role": "user",
                        "content": f"Konteks:\n{context}\n\nPertanyaan: {question}",
                    },
                ],
            )
            return response.choices[0].message.content.strip()

        return self._local_answer(question, sources)

    def _local_answer(self, question: str, sources: list[Source]) -> str:
        question_terms = set(re.findall(r"\w+", question.lower()))
        sentences: list[str] = []
        for source in sources:
            for sentence in re.split(r"(?<=[.!?])\s+|\n+", source.text):
                sentence = sentence.strip()
                if len(sentence) < 25:
                    continue
                terms = set(re.findall(r"\w+", sentence.lower()))
                if question_terms & terms:
                    sentences.append(sentence)
                if len(sentences) >= 4:
                    break
            if len(sentences) >= 4:
                break

        if not sentences:
            return REFUSAL_TEXT

        answer = " ".join(sentences)
        return answer[:1200]

    def _make_summary(self, raw_text: str) -> str:
        compact = re.sub(r"\s+", " ", raw_text).strip()
        if not compact:
            return REFUSAL_TEXT

        if self.llm_client:
            response = self.llm_client.chat.completions.create(
                model=self.settings.llm_model,
                temperature=0,
                messages=[
                    {
                        "role": "system",
                        "content": "Ringkas dokumen kampus hanya berdasarkan teks yang diberikan.",
                    },
                    {
                        "role": "user",
                        "content": (
                            "Buat ringkasan singkat berisi topik utama, tujuan, poin penting, "
                            f"dan instruksi penting dari teks berikut:\n\n{compact[:12000]}"
                        ),
                    },
                ],
            )
            return response.choices[0].message.content.strip()

        sentences = re.split(r"(?<=[.!?])\s+|\n+", compact)
        selected = [sentence.strip() for sentence in sentences if len(sentence.strip()) > 40][:5]
        return " ".join(selected)[:1500] or compact[:1000]

    def _source_to_dict(self, source: Source) -> dict:
        return {
            "document_id": source.document_id,
            "filename": source.filename,
            "page": source.page,
            "chunk_index": source.chunk_index,
            "quote": source.text[:450],
            "score": round(source.score, 4),
        }
