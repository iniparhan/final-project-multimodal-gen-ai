# AI Assistant untuk Tanya Jawab Dokumen Kampus Berbasis RAG

Aplikasi web sederhana untuk upload dokumen kampus dalam format PDF, membuat ringkasan, dan menjawab pertanyaan berdasarkan isi dokumen menggunakan Retrieval-Augmented Generation atau RAG. Sistem membatasi jawaban agar tidak keluar dari konteks PDF yang di-upload.

Jika informasi tidak ditemukan, backend mengembalikan:

```text
Informasi tersebut tidak ditemukan pada dokumen yang di-upload.
```

## Tech Stack

- Frontend: React, Vite, JavaScript, CSS responsif
- Backend: Python, FastAPI, Uvicorn, Pydantic
- PDF processing: PyMuPDF
- LLM: Groq API melalui endpoint OpenAI-compatible bila `GROQ_API_KEY` tersedia
- Embedding: hashing lokal untuk retrieval prototype
- Mode demo lokal: fallback jawaban ekstraktif tanpa API key
- Penyimpanan prototype: SQLite lokal
- Target produksi: PostgreSQL + pgvector untuk metadata, chunk, embedding, dan similarity search

## Struktur Folder

```text
backend/
├─ app.py
├─ core_config.py
├─ requirements.txt
├─ api/routes/chat.py
├─ models/document.py
├─ schemas/chat.py
└─ services/rag_service.py

frontend/
├─ src/App.jsx
├─ src/App.css
├─ src/index.css
└─ src/api/chat.js
```

## Konfigurasi Backend

Salin contoh environment:

```bash
cp backend/.env.example backend/.env
```

Isi sesuai kebutuhan:

```text
GROQ_API_KEY=
GROQ_BASE_URL=https://api.groq.com/openai/v1
DATABASE_URL=sqlite:///./rag_assistant.db
EMBEDDING_MODEL=local-hashing
LLM_MODEL=llama-3.3-70b-versatile
VECTOR_TOP_K=4
CHUNK_SIZE=900
CHUNK_OVERLAP=160
MAX_UPLOAD_MB=20
ALLOW_LOCAL_FALLBACK=true
```

Catatan: API key hanya dipakai backend. Frontend tidak menyimpan atau memanggil API LLM secara langsung.

## How to Run Backend?

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app:app --host 127.0.0.1 --port 8000
```

Backend ada di:

```text
http://127.0.0.1:8000
```

## How to Run Frontend?

```bash
cd frontend
npm install
npm run dev -- --host 127.0.0.1
```

Frontend tersedia di:

```text
http://127.0.0.1:5173/
```

Jika backend dijalankan pada URL lain, buat `frontend/.env`:

```text
VITE_API_BASE_URL=http://127.0.0.1:8000
```

## Endpoint API

```text
GET  /api/health
GET  /api/documents
POST /api/documents/upload
POST /api/chat
GET  /api/documents/{document_id}/summary
GET  /api/conversations/{document_id}
```

Contoh upload:

```bash
curl -F "file=@modul.pdf" http://127.0.0.1:8000/api/documents/upload
```

Contoh chat:

```bash
curl -F "document_id=DOCUMENT_ID" \
  -F "question=Apa saja format pengumpulan tugas?" \
  http://127.0.0.1:8000/api/chat
```

## Pipeline RAG

1. User upload PDF dari frontend.
2. Backend validasi format, ukuran, dan isi file.
3. PyMuPDF mengekstrak teks dan nomor halaman.
4. Teks dibersihkan melalui preprocessing.
5. Teks dibagi menjadi chunk dengan overlap.
6. Setiap chunk diubah menjadi embedding.
7. Chunk, metadata halaman, dan embedding disimpan.
8. Pertanyaan user diubah menjadi embedding.
9. Backend mencari chunk paling relevan dengan cosine similarity.
10. Context hasil retrieval dikirim ke LLM cloud jika API key tersedia.
11. Jawaban dikembalikan bersama sumber kutipan.
12. Jika konteks tidak cukup, backend mengembalikan refusal text.

## Contoh Penggunaan

1. Buka frontend.
2. Upload PDF modul kuliah atau petunjuk praktikum.
3. Baca ringkasan dokumen yang muncul.
4. Tulis pertanyaan seperti:
   - Apa tujuan praktikum ini?
   - Apa saja komponen penilaian?
   - Kapan deadline pengumpulan tugas?
5. Periksa jawaban dan sumber kutipan halaman/chunk.

## Evaluasi Sederhana

Gunakan beberapa pertanyaan yang jawabannya tersedia dan tidak tersedia di PDF.

| No  | Pertanyaan                           | Ada di Dokumen | Jawaban Sistem                                                  | Relevance | Faithfulness | Source Accuracy | Refusal Accuracy | Latency |
| --- | ------------------------------------ | -------------- | --------------------------------------------------------------- | --------- | ------------ | --------------- | ---------------- | ------- |
| 1   | Apa tujuan praktikum ini?            | Ya             | Isi dari aplikasi                                               | Baik      | Baik         | Baik            | -                | ... ms  |
| 2   | Siapa presiden Indonesia tahun 2040? | Tidak          | Informasi tersebut tidak ditemukan pada dokumen yang di-upload. | Baik      | Baik         | -               | Baik             | ... ms  |

## Catatan PostgreSQL + pgvector

Prototype ini memakai SQLite agar mudah dijalankan lokal tanpa Docker/database tambahan. Untuk memenuhi deployment produksi dengan PostgreSQL + pgvector, pindahkan tabel `chunks.embedding` ke tipe `vector`, gunakan extension `pgvector`, dan ganti `_retrieve()` di `backend/services/rag_service.py` menjadi query similarity database seperti:

```sql
ORDER BY embedding <=> :query_embedding
LIMIT :top_k
```
