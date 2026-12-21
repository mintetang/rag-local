const BASE = import.meta.env.VITE_API_BASE || "http://127.0.0.1:8000";

async function call(path, options = {}) {
  const r = await fetch(BASE + path, options);
  if (!r.ok) {
    let msg = `HTTP ${r.status}`;
    try {
      const j = await r.json();
      msg = j.detail || msg;
    } catch {}
    throw new Error(msg);
  }
  return r.json();
}

export const api = {
  health: () => call("/health"),
  documents: () => call("/documents"),
  searchDocumentContent: (query) => call(`/documents/search?q=${encodeURIComponent(query)}`),
  favorites: () => call("/favorites"),
  createFavorite: (data) => call("/favorites", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) }),
  deleteFavorite: (id) => call(`/favorites/${encodeURIComponent(id)}`, { method: "DELETE" }),
  searchHistory: () => call("/search-history"),
  createSearchHistory: (data) => call("/search-history", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) }),
  deleteSearchHistory: (id) => call(`/search-history/${encodeURIComponent(id)}`, { method: "DELETE" }),
  clearSearchHistory: () => call("/search-history", { method: "DELETE" }),
  categories: () => call("/categories"),
  createCategory: (data) => call("/categories", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) }),
  updateCategory: (id, data) => call(`/categories/${encodeURIComponent(id)}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) }),
  deleteCategory: (id) => call(`/categories/${encodeURIComponent(id)}`, { method: "DELETE" }),
  renameDocument: (source, newFilename) => call(`/documents/${encodeURIComponent(source)}/rename`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ new_filename: newFilename }) }),
  assignDocumentCategory: (source, categoryId) => call(`/documents/${encodeURIComponent(source)}/category`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ category_id: Number(categoryId) }) }),
  documentContent: (name) => call(`/documents/content?source=${encodeURIComponent(name)}`),
  documentEditText: (name) => call(`/documents/${encodeURIComponent(name)}/text`),
  updateDocumentText: (name, content) => call(`/documents/${encodeURIComponent(name)}/text`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ content }) }),
  documentDownloadUrl: (name) => `${BASE}/documents/${encodeURIComponent(name)}/download`,
  documentViewUrl: (name, page = 1) => `${BASE}/documents/${encodeURIComponent(name)}/view#page=${encodeURIComponent(page)}`,
  ask: (data) => call("/ask", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) }),
  upload: (file, { onProgress, onUploadComplete } = {}) => new Promise((resolve, reject) => {
    const form = new FormData();
    form.append("file", file);
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${BASE}/documents/upload`);
    xhr.upload.addEventListener("progress", (event) => {
      if (event.lengthComputable && typeof onProgress === "function") onProgress(Math.min(99, Math.round((event.loaded / event.total) * 100)));
    });
    xhr.upload.addEventListener("load", () => { if (typeof onUploadComplete === "function") onUploadComplete(); });
    xhr.addEventListener("load", () => {
      let payload = {};
      try { payload = xhr.responseText ? JSON.parse(xhr.responseText) : {}; } catch {}
      if (xhr.status >= 200 && xhr.status < 300) resolve(payload);
      else reject(new Error(payload.detail || `HTTP ${xhr.status}`));
    });
    xhr.addEventListener("error", () => reject(new Error("Network error while uploading the file.")));
    xhr.addEventListener("abort", () => reject(new Error("Upload was cancelled.")));
    xhr.send(form);
  }),
  delete: (name) => call(`/documents/${encodeURIComponent(name)}`, { method: "DELETE" }),
  conversations: () => call("/conversations"),
  getConversation: (id) => call(`/conversations/${encodeURIComponent(id)}`),
  createConversation: (title = "New chat") => call("/conversations", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ title }) }),
  renameConversation: (id, title) => call(`/conversations/${encodeURIComponent(id)}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ title }) }),
  deleteConversation: (id) => call(`/conversations/${encodeURIComponent(id)}`, { method: "DELETE" }),
};
