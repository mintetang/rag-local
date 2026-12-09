import React, { useEffect, useRef, useState } from "react";
import {
  Sparkles, Send, FileUp, FileText, Download, Trash2, RefreshCw,
  Settings, MessageSquare, Plus, Activity, BookOpen, LoaderCircle, X,
  Pencil, Menu, CheckCircle2, AlertCircle, File, Search,
} from "lucide-react";
import { api } from "./api";
import "./App.css";

function renderInlineMarkdown(text, keyPrefix = "md") {
  const tokenPattern = /(\*\*[^*]+\*\*|__[^_]+__|`[^`]+`|\*[^*\n]+\*|~~[^~]+~~)/g;
  const parts = String(text ?? "").split(tokenPattern);
  return parts.map((part, index) => {
    if (!part) return null;
    if ((part.startsWith("**") && part.endsWith("**")) ||
        (part.startsWith("__") && part.endsWith("__"))) {
      return <strong key={`${keyPrefix}-${index}`}>{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith("`") && part.endsWith("`")) {
      return <code className="inlineCode" key={`${keyPrefix}-${index}`}>{part.slice(1, -1)}</code>;
    }
    if (part.startsWith("~~") && part.endsWith("~~")) {
      return <del key={`${keyPrefix}-${index}`}>{part.slice(2, -2)}</del>;
    }
    if (part.startsWith("*") && part.endsWith("*")) {
      return <em key={`${keyPrefix}-${index}`}>{part.slice(1, -1)}</em>;
    }
    return part;
  });
}

function renderMessageMarkdown(content) {
  const lines = String(content ?? "").replace(/\r\n?/g, "\n").split("\n");
  const blocks = [];
  let paragraph = [];
  let listItems = [];
  let listType = null;
  let quoteLines = [];

  const flushParagraph = () => {
    if (!paragraph.length) return;
    blocks.push(
      <p key={`p-${blocks.length}`}>
        {paragraph.map((line, index) => (
          <React.Fragment key={index}>
            {index > 0 && " "}
            {renderInlineMarkdown(line.trim(), `p-${blocks.length}-${index}`)}
          </React.Fragment>
        ))}
      </p>
    );
    paragraph = [];
  };

  const flushList = () => {
    if (!listItems.length) return;
    const ListTag = listType === "ol" ? "ol" : "ul";
    blocks.push(
      <ListTag key={`list-${blocks.length}`}>
        {listItems.map((item, index) => (
          <li key={index}>{renderInlineMarkdown(item, `li-${blocks.length}-${index}`)}</li>
        ))}
      </ListTag>
    );
    listItems = [];
    listType = null;
  };

  const flushQuote = () => {
    if (!quoteLines.length) return;
    blocks.push(
      <blockquote key={`quote-${blocks.length}`}>
        {quoteLines.map((line, index) => (
          <p key={index}>{renderInlineMarkdown(line, `quote-${blocks.length}-${index}`)}</p>
        ))}
      </blockquote>
    );
    quoteLines = [];
  };

  lines.forEach((line) => {
    const trimmed = line.trim();
    const heading = trimmed.match(/^(#{1,4})\s+(.+)$/);
    const bullet = trimmed.match(/^[-*•]\s+(.+)$/);
    const numbered = trimmed.match(/^\d+[.)]\s+(.+)$/);
    const quote = trimmed.match(/^>\s?(.*)$/);

    if (!trimmed) {
      flushParagraph();
      flushList();
      flushQuote();
    } else if (heading) {
      flushParagraph(); flushList(); flushQuote();
      const level = Math.min(heading[1].length, 3);
      const HeadingTag = `h${level}`;
      blocks.push(<HeadingTag key={`h-${blocks.length}`}>{renderInlineMarkdown(heading[2], `h-${blocks.length}`)}</HeadingTag>);
    } else if (/^(---+|\*\*\*+)$/.test(trimmed)) {
      flushParagraph(); flushList(); flushQuote();
      blocks.push(<hr key={`hr-${blocks.length}`} />);
    } else if (quote) {
      flushParagraph(); flushList();
      quoteLines.push(quote[1]);
    } else if (bullet || numbered) {
      flushParagraph(); flushQuote();
      const nextType = numbered ? "ol" : "ul";
      if (listType && listType !== nextType) flushList();
      listType = nextType;
      listItems.push((bullet || numbered)[1]);
    } else {
      flushList(); flushQuote();
      paragraph.push(trimmed);
    }
  });

  flushParagraph();
  flushList();
  flushQuote();
  return <div className="markdownContent">{blocks}</div>;
}

function groupMessageSources(sources) {
  const groups = new Map();
  (Array.isArray(sources) ? sources : []).forEach((item) => {
    const name = item?.source || item?.filename || item?.name || "Source";
    if (!groups.has(name)) groups.set(name, { name, pages: new Set(), chunks: new Set() });
    const group = groups.get(name);
    if (item?.page != null) group.pages.add(String(item.page));
    else if (item?.chunk_index != null) group.chunks.add(String(item.chunk_index));
  });
  return Array.from(groups.values()).map((group) => ({
    ...group,
    pages: Array.from(group.pages).sort((a, b) => Number(a) - Number(b)),
    chunks: Array.from(group.chunks).sort((a, b) => Number(a) - Number(b)),
  }));
}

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
  // Empty string means search across the entire indexed knowledge base.
  const [selectedSource, setSelectedSource] = useState("");
  const [recentlyUploadedSources, setRecentlyUploadedSources] = useState([]);
  // Document-library filters are display-only; they do not change chat retrieval scope.
  const [documentSearch, setDocumentSearch] = useState("");
  const [documentType, setDocumentType] = useState("all");
  const [documentSort, setDocumentSort] = useState("name_asc");

  const fileRef = useRef(null);
  const scrollRef = useRef(null);
  const composerRef = useRef(null);
  const dropDepth = useRef(0);

  const filteredDocs = docs
    .filter((doc) => {
      const name = String(doc.source || doc.name || "Untitled document");
      const matchesSearch = name.toLocaleLowerCase().includes(documentSearch.trim().toLocaleLowerCase());
      const extension = name.includes(".") ? name.split(".").pop().toLowerCase() : "";
      const matchesType = documentType === "all" || extension === documentType;
      return matchesSearch && matchesType;
    })
    .slice()
    .sort((a, b) => {
      const nameA = String(a.source || a.name || "Untitled document");
      const nameB = String(b.source || b.name || "Untitled document");
      const chunksA = Number(a.chunks ?? 0);
      const chunksB = Number(b.chunks ?? 0);
      if (documentSort === "name_desc") return nameB.localeCompare(nameA, undefined, { sensitivity: "base" });
      if (documentSort === "chunks_desc") return chunksB - chunksA || nameA.localeCompare(nameB, undefined, { sensitivity: "base" });
      if (documentSort === "chunks_asc") return chunksA - chunksB || nameA.localeCompare(nameB, undefined, { sensitivity: "base" });
      return nameA.localeCompare(nameB, undefined, { sensitivity: "base" });
    });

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

  useEffect(() => {
    const input = composerRef.current;
    if (!input) return;
    input.style.height = "auto";
    input.style.height = `${Math.min(input.scrollHeight, 120)}px`;
  }, [text]);

  async function openConversation(id) {
    if (busy || historyLoading) return;
    setHistoryLoading(true);
    setError("");
    try {
      const data = await api.getConversation(id);
      setCurrentConversationId(data.id);
      setSelectedSource("");
      setRecentlyUploadedSources([]);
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
    setSelectedSource("");
    setRecentlyUploadedSources([]);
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
    const queue = valid.map((file, index) => ({
      id: `${Date.now()}-${index}`, file, name: file.name, size: file.size,
      status: "queued", progress: 0, message: "Waiting in queue",
    }));
    setUploadItems(queue);
    setUploading(true);
    const completed = [];
    let failed = 0;
    for (const item of queue) {
      setUploadItems((current) => current.map((entry) => entry.id === item.id
        ? { ...entry, status: "uploading", progress: 0, message: "Uploading file…" }
        : entry));
      try {
        const result = await api.upload(item.file, {
          onProgress: (progress) => setUploadItems((current) => current.map((entry) => entry.id === item.id
            ? { ...entry, status: "uploading", progress, message: `Uploading file… ${progress}%` }
            : entry)),
          onUploadComplete: () => setUploadItems((current) => current.map((entry) => entry.id === item.id
            ? { ...entry, status: "indexing", progress: 100, message: "Upload complete · indexing document…" }
            : entry)),
        });
        const name = result?.source || item.name;
        const chunks = result?.chunks_created ?? result?.chunks;
        setUploadItems((current) => current.map((entry) => entry.id === item.id
          ? { ...entry, status: "success", progress: 100, message: chunks != null ? `Indexed successfully · ${chunks} chunks` : "Uploaded successfully" }
          : entry));
        completed.push(`${name}${chunks != null ? ` (${chunks} chunks)` : ""}`);
      } catch (err) {
        failed += 1;
        setUploadItems((current) => current.map((entry) => entry.id === item.id
          ? { ...entry, status: "error", message: err.message || "Upload failed" }
          : entry));
      }
    }
    setUploading(false);
    await refresh();
    if (completed.length) {
      const uploadedNames = completed.map((entry) => entry.replace(/ \(\d+ chunks?\)$/, ""));
      setRecentlyUploadedSources(uploadedNames);
      setTab("chat");
      setMobileNavOpen(false);
      setMessages((prev) => [...prev, {
        role: "assistant",
        content: completed.map((name) => `Uploaded and indexed: ${name}`).join("\n"),
      }]);
    }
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
      if (selectedSource) payload.source = selectedSource;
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

  function useDocumentSuggestion(source, prompt) {
    setSelectedSource(source);
    setText(prompt);
    setTab("chat");
    setError("");
    requestAnimationFrame(() => composerRef.current?.focus());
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
                <div className="queueHeader">
                  <div>
                    <b>Upload activity</b>
                    <small>
                      {uploading
                        ? `${uploadItems.filter((item) => item.status === "success").length} indexed · ${uploadItems.filter((item) => item.status === "error").length} failed · ${uploadItems.filter((item) => ["queued", "uploading", "indexing"].includes(item.status)).length} remaining`
                        : `${uploadItems.filter((item) => item.status === "success").length} indexed · ${uploadItems.filter((item) => item.status === "error").length} failed · ${uploadItems.length} total`}
                    </small>
                  </div>
                  {!uploading && <button className="textButton" onClick={() => setUploadItems([])}>Clear activity</button>}
                </div>
                {uploadItems.map((item) => <div className={`uploadItem uploadItem-${item.status}`} key={item.id}>
                  <span className="fileIcon"><File size={17} /></span>
                  <div className="uploadInfo">
                    <b title={item.name}>{item.name}</b>
                    <small>{item.size ? `${(item.size / 1024).toFixed(0)} KB · ` : ""}{item.message}</small>
                    {(item.status === "uploading" || item.status === "indexing") && (
                      <div className="uploadProgressTrack" role="progressbar" aria-label={`Upload progress for ${item.name}`} aria-valuemin="0" aria-valuemax="100" aria-valuenow={item.progress || 0}>
                        <span className={item.status === "indexing" ? "uploadProgressBar indexing" : "uploadProgressBar"} style={{ width: `${item.progress || 0}%` }} />
                      </div>
                    )}
                  </div>
                  {item.status === "uploading" || item.status === "indexing" || item.status === "queued"
                    ? <LoaderCircle className="spin statusIcon" size={17} />
                    : item.status === "success"
                      ? <CheckCircle2 className="statusIcon successIcon" size={18} />
                      : <AlertCircle className="statusIcon errorIcon" size={18} />}
                </div>)}
              </div>}
            </div>
            <div className="documentListHeader">
              <div><h2>Indexed documents</h2><small>{documentSearch || documentType !== "all" ? `${filteredDocs.length} of ${docs.length} documents shown` : `${docs.length} ${docs.length === 1 ? "document" : "documents"} in your knowledge base`}</small></div>
              <button className="iconButton" onClick={refresh} title="Refresh documents" aria-label="Refresh documents"><RefreshCw size={16} /></button>
            </div>
            <div className="documentFilters">
              <label className="documentSearch" htmlFor="documentLibrarySearch">
                <Search size={16} />
                <input id="documentLibrarySearch" type="search" value={documentSearch}
                  onChange={(event) => setDocumentSearch(event.target.value)}
                  placeholder="Search by filename…" aria-label="Search documents by filename" />
                {documentSearch && <button type="button" onClick={() => setDocumentSearch("")} aria-label="Clear document search" title="Clear search"><X size={15} /></button>}
              </label>
              <label className="documentFilterSelect">
                <span>File type</span>
                <select value={documentType} onChange={(event) => setDocumentType(event.target.value)} aria-label="Filter documents by file type">
                  <option value="all">All types</option>
                  <option value="pdf">PDF</option>
                  <option value="docx">DOCX</option>
                  <option value="txt">TXT</option>
                  <option value="md">Markdown</option>
                </select>
              </label>
              <label className="documentFilterSelect">
                <span>Sort by</span>
                <select value={documentSort} onChange={(event) => setDocumentSort(event.target.value)} aria-label="Sort documents">
                  <option value="name_asc">Filename (A–Z)</option>
                  <option value="name_desc">Filename (Z–A)</option>
                  <option value="chunks_desc">Most chunks</option>
                  <option value="chunks_asc">Fewest chunks</option>
                </select>
              </label>
              {(documentSearch || documentType !== "all" || documentSort !== "name_asc") &&
                <button className="clearDocumentFilters" type="button" onClick={() => { setDocumentSearch(""); setDocumentType("all"); setDocumentSort("name_asc"); }}>Reset</button>}
            </div>
            {docs.length === 0 ? (
              <div className="emptyState"><FileText size={24} /><b>No documents yet</b><p>Upload a PDF, Word, text or Markdown file to build your knowledge base.</p></div>
            ) : filteredDocs.length === 0 ? (
              <div className="emptyState"><Search size={24} /><b>No matching documents</b><p>Try a different filename or file type, or reset the filters.</p><button className="secondary" type="button" onClick={() => { setDocumentSearch(""); setDocumentType("all"); setDocumentSort("name_asc"); }}>Clear filters</button></div>
            ) : (
              <div className="documentGrid">{filteredDocs.map((doc, index) => {
                const name = doc.source || doc.name || "Untitled document";
                return <article className="documentCard" key={name || index}>
                  <div className="documentMain"><span className="documentIcon"><FileText size={19} /></span><div className="documentName"><b title={name}>{name}</b><small>{doc.chunks ?? "—"} indexed chunks</small></div></div>
                  <div className="documentActions">{ /\.(pdf|docx|txt|md)$/i.test(name) && <a className="download" href={api.documentDownloadUrl(name)} download={name} title={`Download ${name}`}><Download size={15} /><span>Download</span></a> }
                    <button className="delete" onClick={() => removeDocument(name)}><Trash2 size={15} /><span>Delete</span></button></div>
                </article>;
              })}</div>
            )}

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
                        <div className="msgtext">{renderMessageMarkdown(message.content)}</div>
                        {message.sources?.length > 0 && (
                          <div className="sourcebox">
                            <div className="sourceboxHeader">
                              <BookOpen size={14} />
                              <strong>Sources</strong>
                              <span className="sourceCount">
                                {groupMessageSources(message.sources).length} {groupMessageSources(message.sources).length === 1 ? "document" : "documents"}
                              </span>
                            </div>
                            <div className="sourceList">
                              {groupMessageSources(message.sources).map((source) => (
                                <div className="sourceItem" key={source.name}>
                                  <span className="sourceName">
                                    {/\.pdf$/i.test(source.name) ? (
                                      <a
                                        href={api.documentViewUrl(source.name, source.pages[0] || 1)}
                                        target="_blank"
                                        rel="noopener noreferrer"
                                        title={`Open ${source.name}`}
                                      >
                                        <FileText size={13} /> {source.name}
                                      </a>
                                    ) : (
                                      <a
                                        href={api.documentDownloadUrl(source.name)}
                                        target="_blank"
                                        rel="noopener noreferrer"
                                        title={`Open or download ${source.name}`}
                                      >
                                        <FileText size={13} /> {source.name}
                                      </a>
                                    )}
                                  </span>
                                  <span className="sourcePages">
                                    {source.pages.length > 0 && /\.(pdf|docx)$/i.test(source.name) ? (
                                      <>
                                        <span className="sourcePageLabel">Pages </span>
                                        {source.pages.map((page, pageIndex) => (
                                          <React.Fragment key={`${source.name}-page-${page}`}>
                                            {pageIndex > 0 && ", "}
                                            <a
                                              className="sourcePageLink"
                                              href={api.documentViewUrl(source.name, page)}
                                              target="_blank"
                                              rel="noopener noreferrer"
                                              title={`Open ${source.name}, page ${page}`}
                                            >{page}</a>
                                          </React.Fragment>
                                        ))}
                                      </>
                                    ) : source.pages.length > 0 ? (
                                      `Pages ${source.pages.join(", ")}`
                                    ) : source.chunks.length > 0 ? (
                                      `Chunks ${source.chunks.join(", ")}`
                                    ) : "Referenced source"}
                                  </span>
                                </div>
                              ))}
                            </div>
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
              {recentlyUploadedSources.length > 0 && (
                <div style={{
                  maxWidth: 900, margin: "0 auto 12px", padding: "12px 14px",
                  border: "1px solid var(--border, #d9dee7)", borderRadius: 12,
                  background: "var(--panel, #fff)",
                }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 8 }}>
                    <Sparkles size={16} />
                    <strong style={{ fontSize: 14 }}>Suggested actions</strong>
                    <span style={{ color: "var(--muted, #687386)", fontSize: 12 }}>
                      for your newly uploaded document
                    </span>
                    <button type="button" onClick={() => setRecentlyUploadedSources([])}
                      aria-label="Dismiss suggested actions"
                      style={{ marginLeft: "auto", border: 0, background: "transparent", cursor: "pointer" }}>
                      <X size={15} />
                    </button>
                  </div>
                  {recentlyUploadedSources.map((source) => (
                    <div key={source} style={{ marginTop: 8 }}>
                      <div style={{ fontSize: 13, fontWeight: 600, marginBottom: 6 }}>{source}</div>
                      <div style={{ display: "flex", flexWrap: "wrap", gap: 7 }}>
                        {[
                          ["Summarize this document", `Summarize the key points in ${source}.`],
                          ["Extract key points & actions", `Extract the key points, decisions, and action items from ${source}.`],
                          ["Ask questions about it", `What are the main topics covered in ${source}?`],
                          ["Find specific information", `Find the important information and evidence in ${source}.`],
                        ].map(([label, prompt]) => (
                          <button key={label} type="button"
                            onClick={() => useDocumentSuggestion(source, prompt)}
                            style={{
                              border: "1px solid var(--border, #d9dee7)", borderRadius: 8,
                              padding: "7px 10px", background: "var(--surface, #f8fafc)",
                              cursor: "pointer", fontSize: 12,
                            }}>
                            {label}
                          </button>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              )}
              <div style={{
                maxWidth: 900, margin: "0 auto 8px", display: "flex",
                alignItems: "center", gap: 9, flexWrap: "wrap", fontSize: 13,
              }}>
                <label htmlFor="documentScope" style={{ fontWeight: 600 }}>Search scope</label>
                <select id="documentScope" value={selectedSource}
                  onChange={(event) => setSelectedSource(event.target.value)}
                  disabled={busy}
                  style={{
                    maxWidth: "100%", minWidth: 220, padding: "7px 10px",
                    border: "1px solid var(--border, #d9dee7)", borderRadius: 8,
                    background: "var(--panel, #fff)", color: "inherit",
                  }}>
                  <option value="">All Documents</option>
                  {docs.map((doc, index) => {
                    const name = doc.source || doc.name;
                    return name ? <option key={`${name}-${index}`} value={name}>{name}</option> : null;
                  })}
                </select>
                <span style={{ color: "var(--muted, #687386)", fontSize: 12 }}>
                  {selectedSource ? "Answers are restricted to this document." : "Search across your entire knowledge base."}
                </span>
              </div>
              <div className="composer">
                <textarea ref={composerRef} rows="1" placeholder="Ask a question about your documents…"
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
