import { useEffect, useRef, useState } from "react";
import {
  Sparkles, Send, FileUp, FileText, Download, Trash2, RefreshCw,
  Settings, MessageSquare, Plus, Activity, BookOpen, LoaderCircle, X,
  Pencil, Menu, CheckCircle2, AlertCircle, File,
} from "lucide-react";
import { api } from "./api";
import "./App.css";

export default function App() {
  const [health, setHealth] = useState(null);
  const [docs, setDocs] = useState([]);
  const [conversations, setConversations] = useState([]);
  const [currentConversationId, setCurrentConversationId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadItems, setUploadItems] = useState([]);
  const [dragActive, setDragActive] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [error, setError] = useState("");
  const [tab, setTab] = useState("chat");
  const [settings, setSettings] = useState(false);
  const [topK, setTopK] = useState(5);
  const [threshold, setThreshold] = useState(0.3);
  const [historyLoading, setHistoryLoading] = useState(false);

  const fileRef = useRef(null);
  const scrollRef = useRef(null);
  const dropDepth = useRef(0);

  async function refresh() {
    try {
      const [healthData, docsData, conversationData] = await Promise.all([
        api.health(), api.documents(), api.conversations(),
      ]);
      setHealth(healthData);
      setDocs(Array.isArray(docsData) ? docsData : docsData?.documents ?? []);
      setConversations(Array.isArray(conversationData) ? conversationData : conversationData?.conversations ?? []);
      setError("");
    } catch (err) {
      setHealth(null);
      setError(`Backend connection failed: ${err.message}`);
    }
  }

  async function refreshConversations() {
    try {
      const data = await api.conversations();
      setConversations(Array.isArray(data) ? data : data?.conversations ?? []);
    } catch (err) {
      setError(`Could not refresh conversation history: ${err.message}`);
    }
  }

  useEffect(() => { refresh(); }, []);

  useEffect(() => {
    if (scrollRef.current) scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
  }, [messages, busy]);

  async function openConversation(id) {
    if (busy || historyLoading) return;
    setHistoryLoading(true);
    setError("");
    try {
      const data = await api.getConversation(id);
      setCurrentConversationId(data.id);
      setMessages((data.messages || []).map((m) => ({
        role: m.role,
        content: m.content,
        sources: Array.isArray(m.sources) ? m.sources : [],
      })));
      setTab("chat");
      setMobileNavOpen(false);
    } catch (err) {
      setError(`Could not open conversation: ${err.message}`);
    } finally {
      setHistoryLoading(false);
    }
  }

  function startNewChat() {
    if (busy) return;
    setCurrentConversationId(null);
    setMessages([]);
    setText("");
    setTab("chat");
    setMobileNavOpen(false);
    setError("");
  }

  async function renameConversation(conversation) {
    const nextTitle = window.prompt("Rename conversation:", conversation.title || "");
    if (nextTitle === null) return;
    if (!nextTitle.trim()) {
      setError("Conversation title cannot be blank.");
      return;
    }
    try {
      await api.renameConversation(conversation.id, nextTitle.trim());
      await refreshConversations();
    } catch (err) {
      setError(`Rename failed: ${err.message}`);
    }
  }

  async function removeConversation(conversation) {
    if (!window.confirm(`Delete conversation "${conversation.title}"? This cannot be undone.`)) return;
    try {
      await api.deleteConversation(conversation.id);
      if (currentConversationId === conversation.id) startNewChat();
      await refreshConversations();
    } catch (err) {
      setError(`Conversation deletion failed: ${err.message}`);
    }
  }

  async function uploadFiles(fileList) {
    const selected = Array.from(fileList || []);
    if (!selected.length || uploading) return;
    const valid = selected.filter((file) => /\.(pdf|docx|txt|md)$/i.test(file.name));
    const rejected = selected.filter((file) => !/\.(pdf|docx|txt|md)$/i.test(file.name));
    if (rejected.length) setError(`Unsupported file(s): ${rejected.map((f) => f.name).join(", ")}. Supported formats: PDF, DOCX, TXT, MD.`);
    if (!valid.length) return;
    const queue = valid.map((file, index) => ({ id: `${Date.now()}-${index}`, file, name: file.name, size: file.size, status: "queued", message: "Waiting to upload" }));
    setUploadItems(queue);
    setUploading(true);
    const completed = [];
    let failed = 0;
    for (const item of queue) {
      setUploadItems((current) => current.map((entry) => entry.id === item.id ? { ...entry, status: "uploading", message: "Uploading and indexing…" } : entry));
      try {
        const result = await api.upload(item.file);
        const name = result?.source || item.name;
        const chunks = result?.chunks_created ?? result?.chunks;
        setUploadItems((current) => current.map((entry) => entry.id === item.id ? { ...entry, status: "success", message: chunks != null ? `Indexed successfully · ${chunks} chunks` : "Uploaded successfully" } : entry));
        completed.push(`${name}${chunks != null ? ` (${chunks} chunks)` : ""}`);
      } catch (err) {
        failed += 1;
        setUploadItems((current) => current.map((entry) => entry.id === item.id ? { ...entry, status: "error", message: err.message } : entry));
      }
    }
    setUploading(false);
    await refresh();
    if (completed.length) setMessages((prev) => [...prev, { role: "assistant", content: completed.map((name) => `Uploaded and indexed: ${name}`).join("\n") }]);
    if (failed) setError(`${failed} file(s) could not be uploaded. See the upload activity for details.`);
  }

  async function ask() {
    const question = text.trim();
    if (!question || busy) return;
    setText("");
    setMessages((prev) => [...prev, { role: "user", content: question }]);
    setBusy(true);
    try {
      const payload = {
        question,
        top_k: Number(topK),
        min_similarity: Number(threshold),
      };
      if (currentConversationId) payload.conversation_id = currentConversationId;
      const result = await api.ask(payload);
      if (result?.conversation_id) setCurrentConversationId(result.conversation_id);
      setMessages((prev) => [...prev, {
        role: "assistant",
        content: result?.answer || "No answer returned.",
        sources: Array.isArray(result?.sources) ? result.sources : [],
      }]);
      await refreshConversations();
    } catch (err) {
      setMessages((prev) => [...prev, {
        role: "assistant", content: `Request failed: ${err.message}`,
      }]);
      await refreshConversations();
    } finally {
      setBusy(false);
    }
  }

  async function removeDocument(source) {
    if (!window.confirm(`Delete ${source}?`)) return;
    try {
      await api.delete(source);
      await refresh();
    } catch (err) {
      setError(`Delete failed: ${err.message}`);
    }
  }

  function chooseFile() { if (!uploading) fileRef.current?.click(); }
  function selectTab(nextTab) { setTab(nextTab); setMobileNavOpen(false); }

  return (
    <div className="shell">
      {mobileNavOpen && <button className="navScrim" aria-label="Close navigation" onClick={() => setMobileNavOpen(false)} />}
      <aside className={`sidebar ${mobileNavOpen ? "sidebarOpen" : ""}`}>
        <div className="brand">
          <span className="brandicon"><Sparkles /></span>
          <div><b>Local RAG</b><small>Document Intelligence</small></div>
          <button className="mobileClose" onClick={() => setMobileNavOpen(false)} aria-label="Close navigation"><X size={18} /></button>
        </div>

        <button className="newchat" onClick={startNewChat}>
          <Plus size={17} /> New chat
        </button>
        <button className={tab === "chat" ? "nav active" : "nav"} onClick={() => selectTab("chat")}>
          <MessageSquare size={17} /> Chat
        </button>
        <button className={tab === "docs" ? "nav active" : "nav"} onClick={() => selectTab("docs")}>
          <FileText size={17} /> Documents
        </button>

        <div className="kbtitle historyTitle">
          Conversation history
          <button onClick={refreshConversations} title="Refresh conversations"><RefreshCw size={14} /></button>
        </div>
        <div className="conversationList">
          {conversations.length ? conversations.map((conversation) => (
            <div
              className={`conversationItem ${currentConversationId === conversation.id ? "selected" : ""}`}
              key={conversation.id}
            >
              <button
                className="conversationOpen"
                title={conversation.title}
                onClick={() => openConversation(conversation.id)}
                disabled={historyLoading || busy}
              >
                <MessageSquare size={14} />
                <span>{conversation.title || "Untitled conversation"}</span>
              </button>
              <div className="conversationActions">
                <button title="Rename conversation" aria-label="Rename conversation"
                  onClick={() => renameConversation(conversation)}><Pencil size={13} /></button>
                <button title="Delete conversation" aria-label="Delete conversation"
                  onClick={() => removeConversation(conversation)}><Trash2 size={13} /></button>
              </div>
            </div>
          )) : <div className="miniDoc">No conversations yet.</div>}
        </div>

        <div className="kbtitle">
          Knowledge base
          <button onClick={refresh} title="Refresh documents"><RefreshCw size={14} /></button>
        </div>
        <div className="miniDocs">
          {docs.map((doc, index) => (
            <div className="miniDoc" key={doc.source || index}>
              <FileText size={14} />
              <span>{doc.source || doc.name || "Untitled document"}</span>
            </div>
          ))}
        </div>

        <div className="sidebottom">
          <i className={health?.status === "ok" ? "dot online" : "dot"} />
          {health?.status === "ok" ? "Backend connected" : "Backend offline"}
          <button title="Settings" onClick={() => setSettings(true)}><Settings size={16} /></button>
        </div>
      </aside>

      <main>
        <header>
          <div className="headerTitle"><button className="menuBtn" onClick={() => setMobileNavOpen(true)} aria-label="Open navigation"><Menu size={19} /></button>
          <strong>{tab === "chat" ? "Chat" : "Documents"}</strong></div>
          <span className="badge"><Sparkles size={13} /> Local AI</span>
          <div className="headerRight">
            <span className={health?.status === "ok" ? "connected" : "disconnected"}>
              <Activity size={14} /> {health?.status === "ok" ? "Connected" : "Offline"}
            </span>
            <button className="settingsBtn" onClick={() => setSettings(true)}>
              <Settings size={15} /> Settings
            </button>
          </div>
        </header>

        {tab === "docs" ? (
          <section className="docpage">
            <div className="heading">
              <div>
                <h1>Documents</h1>
                <p>Manage PDF, DOCX, TXT, and Markdown files indexed in your local knowledge base.</p>
              </div>
              <button className="primary" onClick={chooseFile} disabled={uploading}><FileUp size={16} /> Add documents</button>
            </div>
            <div className="stats">
              <div><small>Documents</small><b>{docs.length}</b></div>
              <div><small>Indexed chunks</small><b>{health?.chunks ?? "—"}</b></div>
            </div>
            <div className="uploadSection">
              <div className={`drop ${dragActive ? "dragActive" : ""} ${uploading ? "dropDisabled" : ""}`}
                role="button" tabIndex={uploading ? -1 : 0} aria-label="Choose files or drop documents to upload"
                onClick={chooseFile}
                onKeyDown={(event) => { if ((event.key === "Enter" || event.key === " ") && !uploading) { event.preventDefault(); chooseFile(); } }}
                onDragEnter={(event) => { event.preventDefault(); if (!uploading) { dropDepth.current += 1; setDragActive(true); } }}
                onDragOver={(event) => { event.preventDefault(); if (event.dataTransfer) event.dataTransfer.dropEffect = "copy"; }}
                onDragLeave={(event) => { event.preventDefault(); dropDepth.current = Math.max(0, dropDepth.current - 1); if (!dropDepth.current) setDragActive(false); }}
                onDrop={(event) => { event.preventDefault(); dropDepth.current = 0; setDragActive(false); uploadFiles(event.dataTransfer.files); }}>
                <span className="dropIcon"><FileUp size={22} /></span>
                <div><b>Drop documents here</b><p>or <span className="browseText">browse files</span> from your computer</p></div>
                <small>PDF, DOCX, TXT and Markdown · Multiple files supported</small>
              </div>
              {uploadItems.length > 0 && <div className="uploadQueue" aria-live="polite">
                <div className="queueHeader"><div><b>Upload activity</b><small>{uploading ? "Processing selected files…" : `${uploadItems.filter((item) => item.status === "success").length} of ${uploadItems.length} completed`}</small></div>
                  {!uploading && <button className="textButton" onClick={() => setUploadItems([])}>Clear</button>}</div>
                {uploadItems.map((item) => <div className="uploadItem" key={item.id}>
                  <span className="fileIcon"><File size={17} /></span><div className="uploadInfo"><b title={item.name}>{item.name}</b><small>{item.size ? `${(item.size / 1024).toFixed(0)} KB · ` : ""}{item.message}</small></div>
                  {item.status === "uploading" || item.status === "queued" ? <LoaderCircle className="spin statusIcon" size={17} /> : item.status === "success" ? <CheckCircle2 className="statusIcon successIcon" size={18} /> : <AlertCircle className="statusIcon errorIcon" size={18} />}
                </div>)}
              </div>}
            </div>
            <div className="documentListHeader"><div><h2>Indexed documents</h2><small>{docs.length} {docs.length === 1 ? "document" : "documents"} in your knowledge base</small></div><button className="iconButton" onClick={refresh} title="Refresh documents" aria-label="Refresh documents"><RefreshCw size={16} /></button></div>
            {docs.length ? <div className="documentGrid">{docs.map((doc, index) => {
              const name = doc.source || doc.name || "Untitled document";
              return <article className="documentCard" key={name || index}>
                <div className="documentMain"><span className="documentIcon"><FileText size={19} /></span><div className="documentName"><b title={name}>{name}</b><small>{doc.chunks ?? "—"} indexed chunks</small></div></div>
                <div className="documentActions">{ /\.(pdf|docx|txt|md)$/i.test(name) && <a className="download" href={api.documentDownloadUrl(name)} download={name} title={`Download ${name}`}><Download size={15} /><span>Download</span></a> }
                  <button className="delete" onClick={() => removeDocument(name)}><Trash2 size={15} /><span>Delete</span></button></div>
              </article>;
            })}</div> : <div className="emptyState"><FileText size={24} /><b>No documents yet</b><p>Upload a PDF, Word, text or Markdown file to build your knowledge base.</p></div>}

          </section>
        ) : (
          <section className="chat">
            <div className="scroll" ref={scrollRef}>
              {!messages.length ? (
                <div className="welcome">
                  <div className="welicon"><Sparkles /></div>
                  <h1>Ask your documents.</h1>
                  <p>Your local AI assistant answers using your indexed documents.</p>
                  <div className="prompts">
                    {["Summarize my uploaded documents", "What are the key points?",
                      "What digital transformation solutions are discussed?"].map((prompt) => (
                      <button key={prompt} onClick={() => setText(prompt)}>
                        <BookOpen size={15} /> {prompt}
                      </button>
                    ))}
                  </div>
                  <button className="uploadPrompt" onClick={chooseFile}>
                    <FileUp size={16} /> Upload a document to get started
                  </button>
                </div>
              ) : (
                <div className="messages">
                  {messages.map((message, index) => (
                    <div className={`msg ${message.role}`} key={message.id || index}>
                      <div className="avatar">{message.role === "assistant" ? <Sparkles size={16} /> : "U"}</div>
                      <div className="msgbody">
                        <label>{message.role === "assistant" ? "Local RAG" : "You"}</label>
                        <div className="msgtext">{message.content}</div>
                        {message.sources?.length > 0 && (
                          <div className="sourcebox">
                            <BookOpen size={14} /> <b>Sources</b>
                            {message.sources.map((source, sourceIndex) => (
                              <span key={sourceIndex}>
                                {source.source || source.filename || "Source"}
                                {source.page != null ? ` · p.${source.page}` :
                                  source.chunk_index != null ? ` · chunk ${source.chunk_index}` : ""}
                              </span>
                            ))}
                          </div>
                        )}
                      </div>
                    </div>
                  ))}
                  {busy && (
                    <div className="msg assistant">
                      <div className="avatar"><Sparkles size={16} /></div>
                      <div className="msgbody">
                        <label>Local RAG</label>
                        <p className="loading"><LoaderCircle className="spin" size={16} /> Searching and generating…</p>
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>
            <div className="composerWrap">
              <div className="composer">
                <textarea rows="1" placeholder="Ask a question about your documents…"
                  value={text} onChange={(event) => setText(event.target.value)}
                  onKeyDown={(event) => {
                    if (event.key === "Enter" && !event.shiftKey) {
                      event.preventDefault(); ask();
                    }
                  }} />
                <button className="send" disabled={!text.trim() || busy} onClick={ask} title="Send question">
                  <Send size={17} />
                </button>
              </div>
              <div className="hint">
                Grounded answers from your local documents
                <button onClick={() => setSettings(true)}>Retrieval settings</button>
              </div>
            </div>
          </section>
        )}
      </main>

      <input hidden type="file" multiple
        accept=".pdf,application/pdf,.docx,application/vnd.openxmlformats-officedocument.wordprocessingml.document,.txt,text/plain,.md,text/markdown"
        ref={fileRef}
        onChange={(event) => { uploadFiles(event.target.files); event.target.value = ""; }} />

      {error && <div className="errorToast"><span>{error}</span><button onClick={() => setError("")}><X size={15} /></button></div>}

      {settings && (
        <div className="overlay" onClick={() => setSettings(false)}>
          <div className="modal" onClick={(event) => event.stopPropagation()}>
            <div className="modalhead">
              <div><h2>Retrieval settings</h2><p>Applied to your next question.</p></div>
              <button onClick={() => setSettings(false)} aria-label="Close settings"><X /></button>
            </div>
            <div className="setting">
              <div><b>Top-K chunks</b><small>Maximum chunks to retrieve</small></div>
              <input type="number" min="1" max="50" value={topK}
                onChange={(event) => setTopK(Math.min(50, Math.max(1, Number(event.target.value))))} />
            </div>
            <div className="setting vertical">
              <b>Minimum similarity</b><small>Filter lower relevance chunks</small>
              <div className="range">
                <input type="range" min="0" max="1" step="0.05" value={threshold}
                  onChange={(event) => setThreshold(Number(event.target.value))} />
                <output>{threshold.toFixed(2)}</output>
              </div>
            </div>
            <div className="modalfoot">
              <button className="secondary" onClick={() => { setTopK(5); setThreshold(0.3); }}>Reset defaults</button>
              <button className="primary" onClick={() => setSettings(false)}>Done</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
