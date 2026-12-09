const BASE = import.meta.env.VITE_API_BASE || "http://127.0.0.1:8000";
async function call(path, options = {}) {
  const r = await fetch(BASE + path, options);
  if (!r.ok) {
    let msg = `HTTP ${r.status}`;
    try { const j = await r.json(); msg = j.detail || msg; } catch {}
    throw new Error(msg);
  }
  return r.json();
}
export const api = {
  health: () => call("/health"),
  documents: () => call("/documents"),
  documentDownloadUrl: (name) => `${BASE}/documents/${encodeURIComponent(name)}/download`,
  ask: (data) => call("/ask", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) }),
  upload: (file) => { const f = new FormData(); f.append("file", file); return call("/documents/upload", { method: "POST", body: f }); },
  delete: (name) => call(`/documents/${encodeURIComponent(name)}`, { method: "DELETE" }),
  conversations: () => call("/conversations"),
  getConversation: (id) => call(`/conversations/${encodeURIComponent(id)}`),
  createConversation: (title = "New chat") => call("/conversations", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ title }) }),
  renameConversation: (id, title) => call(`/conversations/${encodeURIComponent(id)}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ title }) }),
  deleteConversation: (id) => call(`/conversations/${encodeURIComponent(id)}`, { method: "DELETE" }),
};
