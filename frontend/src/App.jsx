import { useEffect, useMemo, useState } from 'react'
import {
  askQuestion,
  fetchConversations,
  fetchDocuments,
  fetchSummary,
  uploadDocument,
} from './api/chat'
import './App.css'

function App() {
  const [documents, setDocuments] = useState([])
  const [activeDocument, setActiveDocument] = useState(null)
  const [summary, setSummary] = useState('')
  const [messages, setMessages] = useState([])
  const [question, setQuestion] = useState('')
  const [status, setStatus] = useState('')
  const [error, setError] = useState('')
  const [isUploading, setIsUploading] = useState(false)
  const [isAsking, setIsAsking] = useState(false)

  useEffect(() => {
    fetchDocuments()
      .then((data) => {
        setDocuments(data.documents)
        if (data.documents[0]) setActiveDocument(data.documents[0])
      })
      .catch((err) => {
        console.error('fetchDocuments failed:', err)
        setStatus(`Gagal memuat dokumen: ${err.message}`)
      })
  }, [])

  useEffect(() => {
    if (!activeDocument?.id) return
    Promise.all([
      fetchSummary(activeDocument.id),
      fetchConversations(activeDocument.id),
    ])
      .then(([summaryData, conversationData]) => {
        setSummary(summaryData.summary)
        setMessages(conversationData.conversations)
      })
      .catch((err) => {
        console.error('fetch document details failed:', err)
        setError(err.message)
      })
  }, [activeDocument])

  const documentStats = useMemo(() => {
    if (!activeDocument) return 'Belum ada dokumen'
    return `${activeDocument.chunks || 0} chunk tersimpan`
  }, [activeDocument])

  async function handleUpload(event) {
    const file = event.target.files?.[0]
    if (!file) return
    setError('')
    setStatus('')
    setIsUploading(true)
    try {
      const uploaded = await uploadDocument(file)
      const docs = await fetchDocuments()
      setDocuments(docs.documents)
      setActiveDocument(docs.documents.find((doc) => doc.id === uploaded.document_id) || docs.documents[0])
      setSummary(uploaded.summary)
      setMessages([])
      setStatus(`Dokumen "${uploaded.filename}" selesai diproses menjadi ${uploaded.chunks} chunk.`)
    } catch (err) {
      console.error('uploadDocument failed:', err)
      setError(err.message)
    } finally {
      setIsUploading(false)
      event.target.value = ''
    }
  }

  async function handleAsk(event) {
    event.preventDefault()
    if (!activeDocument?.id || !question.trim()) return
    const currentQuestion = question.trim()
    setQuestion('')
    setError('')
    setIsAsking(true)
    try {
      const result = await askQuestion(activeDocument.id, currentQuestion)
      setMessages((items) => [...items, result])
    } catch (err) {
      setError(err.message)
      setQuestion(currentQuestion)
    } finally {
      setIsAsking(false)
    }
  }

  return (
    <main className="app-shell">
      <aside className="sidebar">
        <div className="brand-block">
          <span className="eyebrow">RAG Kampus</span>
          <h1>AI Assistant Dokumen Kampus</h1>
          <p>Upload PDF, ajukan pertanyaan, dan verifikasi jawaban melalui sumber kutipan.</p>
        </div>

        <label className="upload-box">
          <input type="file" accept="application/pdf" onChange={handleUpload} />
          <span>{isUploading ? 'Memproses PDF...' : 'Upload PDF'}</span>
          <small>Modul kuliah, petunjuk praktikum, pedoman tugas, atau dokumen akademik.</small>
        </label>

        <section className="panel">
          <div className="panel-heading">
            <h2>Dokumen</h2>
            <span>{documents.length}</span>
          </div>
          <div className="document-list">
            {documents.length === 0 && <p className="muted">Belum ada dokumen diproses.</p>}
            {documents.map((doc) => (
              <button
                className={activeDocument?.id === doc.id ? 'document-item active' : 'document-item'}
                key={doc.id}
                onClick={() => setActiveDocument(doc)}
                type="button"
              >
                <strong>{doc.filename}</strong>
                <span>{doc.chunks} chunk</span>
              </button>
            ))}
          </div>
        </section>
      </aside>

      <section className="workspace">
        <header className="topbar">
          <div>
            <span className="eyebrow">Dokumen aktif</span>
            <h2>{activeDocument?.filename || 'Pilih atau upload dokumen PDF'}</h2>
          </div>
          <span className="status-pill">{documentStats}</span>
        </header>

        {(status || error) && (
          <div className={error ? 'notice error' : 'notice'}>
            {error || status}
          </div>
        )}

        <section className="summary-band">
          <div className="section-title">
            <h2>Ringkasan Dokumen</h2>
            <span>Berbasis isi PDF</span>
          </div>
          <p>{summary || 'Ringkasan akan muncul setelah dokumen PDF selesai di-upload.'}</p>
        </section>

        <section className="chat-layout">
          <div className="chat-panel">
            <div className="section-title">
              <h2>Chat</h2>
              <span>{messages.length} percakapan</span>
            </div>
            <div className="messages">
              {messages.length === 0 && (
                <div className="empty-state">
                  Tanyakan format pengumpulan tugas, tujuan praktikum, aturan laporan, atau komponen penilaian.
                </div>
              )}
              {messages.map((message, index) => (
                <article className="message" key={`${message.question}-${index}`}>
                  <div className="bubble user">{message.question}</div>
                  <div className="bubble assistant">
                    <p>{message.answer}</p>
                    <span>{message.latency_ms} ms</span>
                  </div>
                  {message.sources?.length > 0 && (
                    <div className="sources">
                      {message.sources.map((source) => (
                        <details key={`${source.chunk_index}-${source.page}`}>
                          <summary>
                            Halaman {source.page}, chunk {source.chunk_index} - score {source.score}
                          </summary>
                          <p>{source.quote}</p>
                        </details>
                      ))}
                    </div>
                  )}
                </article>
              ))}
            </div>

            <form className="composer" onSubmit={handleAsk}>
              <input
                disabled={!activeDocument || isAsking}
                onChange={(event) => setQuestion(event.target.value)}
                placeholder="Tulis pertanyaan berdasarkan dokumen..."
                value={question}
              />
              <button disabled={!activeDocument || isAsking || !question.trim()} type="submit">
                {isAsking ? 'Mengambil konteks...' : 'Kirim'}
              </button>
            </form>
          </div>

          <aside className="rules-panel">
            <h2>Batasan RAG</h2>
            <ul>
              <li>Jawaban dibuat hanya dari chunk PDF yang paling relevan.</li>
              <li>Jika konteks tidak cukup, sistem menolak menjawab.</li>
              <li>API key dan proses LLM hanya berada di backend.</li>
              <li>Sumber kutipan ditampilkan untuk verifikasi.</li>
            </ul>
          </aside>
        </section>
      </section>
    </main>
  )
}

export default App
