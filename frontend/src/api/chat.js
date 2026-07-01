const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

async function parseResponse(response) {
  const text = await response.text();
  let data = {};
  if (text) {
    try {
      data = JSON.parse(text);
    } catch (error) {
      throw new Error(
        `Response dari ${response.url} bukan JSON valid. Status ${response.status}. Body: ${text.slice(0, 200)}`,
      );
    }
  }

  if (!response.ok) {
    throw new Error(
      data.detail ||
        `Request ke ${response.url} gagal dengan status ${response.status}.`,
    );
  }

  return data;
}

export async function fetchDocuments() {
  const response = await fetch(`${API_BASE_URL}/api/documents`);
  return parseResponse(response);
}

export async function uploadDocument(file) {
  const formData = new FormData();
  formData.append("file", file);
  const response = await fetch(`${API_BASE_URL}/api/documents/upload`, {
    method: "POST",
    body: formData,
  });
  return parseResponse(response);
}

export async function askQuestion(documentId, question) {
  const formData = new FormData();
  formData.append("document_id", documentId);
  formData.append("question", question);
  const response = await fetch(`${API_BASE_URL}/api/chat`, {
    method: "POST",
    body: formData,
  });
  return parseResponse(response);
}

export async function fetchSummary(documentId) {
  const response = await fetch(
    `${API_BASE_URL}/api/documents/${documentId}/summary`,
  );
  return parseResponse(response);
}

export async function fetchConversations(documentId) {
  const response = await fetch(
    `${API_BASE_URL}/api/conversations/${documentId}`,
  );
  return parseResponse(response);
}
