import { useEffect, useRef, useState } from "react";
import {
  Sparkles, Send, FileUp, FileText, Download, Trash2, RefreshCw,
  Settings, MessageSquare, Plus, Activity, BookOpen, LoaderCircle, X,
  Pencil,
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
  const [error, setError] = useState("");
  const [tab, setTab] = useState("chat");
  const [settings, setSettings] = useState(false);
  const [topK, setTopK] = useState(5);
  const [threshold, setThreshold] = useState(0.3);
  const [historyLoading, setHistoryLoading] = useState(false);

  const fileRef = useRef(null);
  const scrollRef = useRef(null);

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

  async function upload(file) {
    if (!file) return;
    const lowerName = file.name.toLowerCase();
    if (!/\.(pdf|docx|txt|md)$/i.test(lowerName)) {
      setError("Please choose a PDF, DOCX, TXT, or MD file.");
      return;
    }
    setUploading(true);
    setError("");
    try {
      const result = await api.upload(file);
      const sourceName = result?.source || file.name;
      const chunkCount = result?.chunks_created ?? result?.chunks;
      const chunkText = chunkCount ? ` (${chunkCount} chunks)` : "";
      setMessages((prev) => [...prev, {
        role: "assistant", content: `Uploaded and indexed: ${sourceName}${chunkText}`,
      }]);
      await refresh();
    } catch (err) {
      setError(`Upload failed: ${err.message}`);
    } finally {
      setUploading(false);
    }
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

  function chooseFile() { fileRef.current?.click(); }

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          <span className="brandicon"><Sparkles /></span>
          <div><b>Local RAG</b><small>Document Intelligence</small></div>
        </div>

        <button className="newchat" onClick={startNewChat}>
          <Plus size={17} /> New chat
        </button>
        <button className={tab === "chat" ? "nav active" : "nav"} onClick={() => setTab("chat")}>
          <MessageSquare size={17} /> Chat
        </button>
        <button className={tab === "docs" ? "nav active" : "nav"} onClick={() => setTab("docs")}>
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
          <strong>{tab === "chat" ? "Chat" : "Documents"}</strong>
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
              <button className="primary" onClick={chooseFile} disabled={uploading}>
                <FileUp size={16} /> {uploading ? "Uploading…" : "Upload files"}
              </button>
            </div>
            <div className="stats">
              <div><small>Documents</small><b>{docs.length}</b></div>
              <div><small>Indexed chunks</small><b>{health?.chunks ?? "—"}</b></div>
            </div>
            <div className="table">
              <div className="thead"><span>File name</span><span>Chunks</span><span>Action</span></div>
              {docs.length ? docs.map((doc, index) => (
                <div className="trow" key={doc.source || index}>
                  <span className="filename">
                    <FileText size={17} /> {doc.source || doc.name || "Untitled document"}
                    { /\.(pdf|docx|txt|md)$/i.test(doc.source || doc.name || "") && (
                      <a href={api.documentDownloadUrl(doc.source || doc.name)}
                        download={doc.source || doc.name} title={`Download ${doc.source || doc.name}`}
                        style={{ marginLeft: "auto", display: "inline-flex", alignItems: "center", gap: 5, color: "#2563eb", textDecoration: "none", whiteSpace: "nowrap" }}>
                        <Download size={14} /> Download
                      </a>
                    )}
                  </span>
                  <span>{doc.chunks ?? "—"}</span>
                  <button className="delete" onClick={() => removeDocument(doc.source || doc.name)}>
                    <Trash2 size={15} /> Delete
                  </button>
                </div>
              )) : <div className="empty">No documents indexed yet.</div>}
            </div>
            <div className="drop" onClick={chooseFile}
              onDragOver={(event) => event.preventDefault()}
              onDrop={(event) => { event.preventDefault(); upload(event.dataTransfer.files?.[0]); }}>
              <FileUp />
              <b>Drop a supported file here, or browse files</b>
              <small>Supported formats: PDF, DOCX, TXT, MD</small>
            </div>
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

      <input hidden type="file"
        accept=".pdf,application/pdf,.docx,application/vnd.openxmlformats-officedocument.wordprocessingml.document,.txt,text/plain,.md,text/markdown"
        ref={fileRef}
        onChange={(event) => { upload(event.target.files?.[0]); event.target.value = ""; }} />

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
