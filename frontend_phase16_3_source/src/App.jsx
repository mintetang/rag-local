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
  const [categories, setCategories] = useState([]);
  const [selectedUploadCategory, setSelectedUploadCategory] = useState("");
  const [documentCategory, setDocumentCategory] = useState("all");
  const [categoryManagerOpen, setCategoryManagerOpen] = useState(false);
  const [categoryName, setCategoryName] = useState("");
  const [categoryDescription, setCategoryDescription] = useState("");
  const [editingCategoryId, setEditingCategoryId] = useState(null);
  const [categoryBusy, setCategoryBusy] = useState(false);
  const [categoryError, setCategoryError] = useState("");
  const [documentCategoryDraft, setDocumentCategoryDraft] = useState("");
  const [conversations, setConversations] = useState([]);
  const [currentConversationId, setCurrentConversationId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadingPastedText, setUploadingPastedText] = useState(false);
  const [uploadItems, setUploadItems] = useState([]);
  const [pastedText, setPastedText] = useState("");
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
  const [contentSearch, setContentSearch] = useState("");
  const [contentSearchResults, setContentSearchResults] = useState(null);
  const [contentSearchBusy, setContentSearchBusy] = useState(false);
  const [contentSearchError, setContentSearchError] = useState("");
  const [documentType, setDocumentType] = useState("all");
  const [documentSort, setDocumentSort] = useState("name_asc");
  const [selectedDocument, setSelectedDocument] = useState(null);
  const [documentContent, setDocumentContent] = useState(null);
  const [documentContentLoading, setDocumentContentLoading] = useState(false);
  const [documentContentError, setDocumentContentError] = useState("");
  const [documentEditMode, setDocumentEditMode] = useState(false);
  const [documentEditText, setDocumentEditText] = useState("");
  const [documentEditLoading, setDocumentEditLoading] = useState(false);
  const [documentEditSaving, setDocumentEditSaving] = useState(false);
  const [documentEditError, setDocumentEditError] = useState("");
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [deletingSource, setDeletingSource] = useState("");
  const [successNotice, setSuccessNotice] = useState("");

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
      const matchesCategory = documentCategory === "all" || String(doc.category_id) === String(documentCategory);
      return matchesSearch && matchesType && matchesCategory;
    })
    .slice()
    .sort((a, b) => {
      const nameA = String(a.source || a.name || "Untitled document");
      const nameB = String(b.source || b.name || "Untitled document");
      const chunksA = Number(a.chunks ?? 0);
      const chunksB = Number(b.chunks ?? 0);
      const createdA = a.created_at ? new Date(a.created_at).getTime() : 0;
      const createdB = b.created_at ? new Date(b.created_at).getTime() : 0;
      const modifiedA = a.updated_at ? new Date(a.updated_at).getTime() : 0;
      const modifiedB = b.updated_at ? new Date(b.updated_at).getTime() : 0;
      if (documentSort === "name_desc") return nameB.localeCompare(nameA, undefined, { sensitivity: "base" });
      if (documentSort === "modified_desc") return modifiedB - modifiedA || nameA.localeCompare(nameB, undefined, { sensitivity: "base" });
      if (documentSort === "modified_asc") return modifiedA - modifiedB || nameA.localeCompare(nameB, undefined, { sensitivity: "base" });
      if (documentSort === "created_desc") return createdB - createdA || nameA.localeCompare(nameB, undefined, { sensitivity: "base" });
      if (documentSort === "created_asc") return createdA - createdB || nameA.localeCompare(nameB, undefined, { sensitivity: "base" });
      if (documentSort === "chunks_desc") return chunksB - chunksA || nameA.localeCompare(nameB, undefined, { sensitivity: "base" });
      if (documentSort === "chunks_asc") return chunksA - chunksB || nameA.localeCompare(nameB, undefined, { sensitivity: "base" });
      return nameA.localeCompare(nameB, undefined, { sensitivity: "base" });
    });

  const visibleDocs = contentSearchResults === null
    ? filteredDocs
    : filteredDocs.filter((doc) => contentSearchResults.some(
        (result) => result.source === (doc.source || doc.name)
      ));

  async function searchDocumentContent() {
    const query = contentSearch.trim();
    if (!query || contentSearchBusy) {
      if (!query) setContentSearchError("Enter a keyword or phrase to search document content.");
      return;
    }
    setContentSearchBusy(true);
    setContentSearchError("");
    try {
      const response = await api.searchDocumentContent(query);
      setContentSearchResults(Array.isArray(response?.results) ? response.results : []);
    } catch (err) {
      setContentSearchResults(null);
      setContentSearchError(`Content search failed: ${err.message}`);
    } finally {
      setContentSearchBusy(false);
    }
  }

  function clearContentSearch() {
    setContentSearch("");
    setContentSearchResults(null);
    setContentSearchError("");
  }

  async function refresh() {
    try {
      const [healthData, docsData, conversationData, categoryData] = await Promise.all([
        api.health(), api.documents(), api.conversations(), api.categories(),
      ]);
      setHealth(healthData);
      setDocs(Array.isArray(docsData) ? docsData : docsData?.documents ?? []);
      const nextCategories = Array.isArray(categoryData) ? categoryData : categoryData?.categories ?? [];
      setCategories(nextCategories);
      setSelectedUploadCategory((current) => current || String(nextCategories.find((c) => c.name === "General")?.id ?? nextCategories[0]?.id ?? ""));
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
        let categoryMessage = "";
        if (selectedUploadCategory) {
          try {
            await api.assignDocumentCategory(name, selectedUploadCategory);
            const categoryLabel = categories.find((c) => String(c.id) === String(selectedUploadCategory))?.name;
            categoryMessage = categoryLabel ? ` · ${categoryLabel}` : "";
          } catch (categoryErr) {
            categoryMessage = ` · category assignment failed: ${categoryErr.message}`;
          }
        }
        const chunks = result?.chunks_created ?? result?.chunks;
        setUploadItems((current) => current.map((entry) => entry.id === item.id
          ? { ...entry, status: "success", progress: 100, message: `${chunks != null ? `Indexed successfully · ${chunks} chunks` : "Uploaded successfully"}${categoryMessage}` }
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

  async function uploadPastedText() {
    const content = pastedText;
    if (!content.trim()) {
      setError("Please paste or type some text before uploading.");
      return;
    }
    if (uploading) {
      setError("Another upload is already in progress. Please wait for it to finish.");
      return;
    }

    const now = new Date();
    const pad = (value, length = 2) => String(value).padStart(length, "0");
    const filename = `Pasted_Text_${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}_${pad(now.getHours())}${pad(now.getMinutes())}${pad(now.getSeconds())}_${pad(now.getMilliseconds(), 3)}.txt`;
    const file = new window.File([content], filename, { type: "text/plain;charset=utf-8" });
    const itemId = `pasted-${Date.now()}`;
    const queueItem = {
      id: itemId, file, name: filename, size: file.size,
      status: "uploading", progress: 0, message: "Starting text upload…",
    };

    // Show immediate feedback before making the network request.
    setError("");
    setUploadItems((current) => [...current, queueItem]);
    setUploading(true);
    setUploadingPastedText(true);
    setPastedText("");

    try {
      const result = await api.upload(file, {
        onProgress: (progress) => setUploadItems((current) => current.map((entry) => entry.id === itemId
          ? { ...entry, status: "uploading", progress, message: `Uploading text… ${progress}%` }
          : entry)),
        onUploadComplete: () => setUploadItems((current) => current.map((entry) => entry.id === itemId
          ? { ...entry, status: "indexing", progress: 100, message: "Upload complete · indexing document…" }
          : entry)),
      });

      const name = result?.source || filename;
      let categoryMessage = "";
      if (selectedUploadCategory) {
        try {
          await api.assignDocumentCategory(name, selectedUploadCategory);
          const categoryLabel = categories.find((category) => String(category.id) === String(selectedUploadCategory))?.name;
          categoryMessage = categoryLabel ? ` · ${categoryLabel}` : "";
        } catch (categoryErr) {
          categoryMessage = ` · category assignment failed: ${categoryErr.message}`;
        }
      }

      const chunks = result?.chunks_created ?? result?.chunks;
      setUploadItems((current) => current.map((entry) => entry.id === itemId
        ? { ...entry, name, status: "success", progress: 100, message: `${chunks != null ? `Indexed successfully · ${chunks} chunks` : "Uploaded successfully"}${categoryMessage}` }
        : entry));
      setRecentlyUploadedSources([name]);
      await refresh();
      setTab("chat");
      setMobileNavOpen(false);
      setMessages((previous) => [...previous, {
        role: "assistant",
        content: `Uploaded and indexed: ${name}${chunks != null ? ` (${chunks} chunks)` : ""}`,
      }]);
    } catch (err) {
      const message = err?.message || "Text upload failed for an unknown reason.";
      setUploadItems((current) => current.map((entry) => entry.id === itemId
        ? { ...entry, status: "error", message }
        : entry));
      setError(`Text upload failed: ${message}`);
    } finally {
      setUploading(false);
      setUploadingPastedText(false);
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

  async function openDocumentDetails(source) {
    setDocumentEditMode(false);
    setDocumentEditText("");
    setDocumentEditError("");
    setSelectedDocument(source);
    setDocumentCategoryDraft("");
    setCategoryError("");
    setDocumentContent(null);
    setDocumentContentError("");
    setDocumentContentLoading(true);
    try {
      const result = await api.documentContent(source);
      setDocumentContent(result);
    } catch (err) {
      setDocumentContentError(err.message || "Could not load document content.");
    } finally {
      setDocumentContentLoading(false);
    }
  }

  async function startEditingDocumentText(source = selectedDocument) {
    if (!source || !source.toLowerCase().endsWith(".txt")) return;
    if (source !== selectedDocument) {
      await openDocumentDetails(source);
    }
    setDocumentEditLoading(true);
    setDocumentEditError("");
    try {
      const result = await api.documentEditText(source);
      setDocumentEditText(result.content ?? "");
      setDocumentEditMode(true);
    } catch (err) {
      setDocumentEditError(err.message || "Could not load the TXT file for editing.");
    } finally {
      setDocumentEditLoading(false);
    }
  }

  function cancelEditingDocumentText() {
    setDocumentEditMode(false);
    setDocumentEditText("");
    setDocumentEditError("");
  }

  async function saveDocumentText() {
    if (!selectedDocument || documentEditSaving) return;
    setDocumentEditSaving(true);
    setDocumentEditError("");
    try {
      await api.updateDocumentText(selectedDocument, documentEditText);
      setDocumentEditMode(false);
      setDocumentEditText("");
      setDocumentContentLoading(true);
      const [contentResult] = await Promise.all([api.documentContent(selectedDocument), refresh()]);
      setDocumentContent(contentResult);
      setDocumentContentError("");
      setSuccessNotice(`Updated "${selectedDocument}" and re-indexed its content. Other documents were not changed.`);
    } catch (err) {
      setDocumentEditError(err.message || "Could not save the TXT document.");
    } finally {
      setDocumentContentLoading(false);
      setDocumentEditSaving(false);
    }
  }

  function closeDocumentDetails() {
    setDocumentEditMode(false);
    setDocumentEditText("");
    setDocumentEditError("");
    setSelectedDocument(null);
    setDocumentCategoryDraft("");
    setDocumentContent(null);
    setDocumentContentError("");
  }

  function getChunkText(chunk) {
    if (typeof chunk === "string") return chunk;
    const value = chunk?.content ?? chunk?.text ?? chunk?.page_content ?? chunk?.chunk_text;
    return typeof value === "string" ? value : "";
  }

  function useDocumentSuggestion(source, prompt) {
    setSelectedSource(source);
    setText(prompt);
    setTab("chat");
    setError("");
    requestAnimationFrame(() => composerRef.current?.focus());
  }

  function requestDocumentDelete(source) {
    if (!source || deletingSource) return;
    setDeleteTarget(source);
    setSuccessNotice("");
  }

  async function confirmDocumentDelete() {
    const source = deleteTarget;
    if (!source || deletingSource) return;
    setDeletingSource(source);
    setError("");
    try {
      await api.delete(source);
      setDeleteTarget(null);
      if (selectedDocument === source) closeDocumentDetails();
      if (selectedSource === source) setSelectedSource("");
      setRecentlyUploadedSources((current) => current.filter((name) => name !== source));
      await refresh();
      setSuccessNotice(`Deleted "${source}". The indexed content and original file were removed.`);
    } catch (err) {
      setDeleteTarget(null);
      setError(`Delete failed for "${source}": ${err.message}`);
    } finally {
      setDeletingSource("");
    }
  }

  async function renameDocument(source) {
    const oldName = source;
    if (!oldName) return;
    const entered = window.prompt("Enter the new filename (keep the same file extension):", oldName);
    if (entered == null) return;
    const newName = entered.trim();
    if (!newName || newName === oldName) return;

    const detailsWereOpen = selectedDocument === oldName;
    setError("");
    setSuccessNotice("");
    try {
      await api.renameDocument(oldName, newName);
      if (detailsWereOpen) setSelectedDocument(newName);
      setSelectedSource((current) => current === oldName ? newName : current);
      setRecentlyUploadedSources((current) => current.map((name) => name === oldName ? newName : name));
      setMessages((current) => current.map((message) => ({
        ...message,
        sources: Array.isArray(message.sources) ? message.sources.map((item) => {
          if (!item || typeof item !== "object") return item;
          const updated = { ...item };
          ["source", "filename", "name"].forEach((key) => { if (updated[key] === oldName) updated[key] = newName; });
          return updated;
        }) : message.sources,
      })));

      if (detailsWereOpen) {
        setDocumentContent(null);
        setDocumentContentError("");
        setDocumentContentLoading(true);
        try {
          const content = await api.documentContent(newName);
          setDocumentContent(content);
        } catch (previewError) {
          setDocumentContentError(`Renamed successfully, but the preview could not be reloaded: ${previewError.message}`);
        } finally {
          setDocumentContentLoading(false);
        }
      }

      try { await refresh(); } catch { /* The rename itself has already succeeded. */ }
      setSuccessNotice(`Renamed "${oldName}" to "${newName}". Indexed chunks and embeddings were preserved.`);
    } catch (err) {
      setError(`Rename failed: ${err.message}`);
    }
  }

  async function saveCategory(event) {
    event.preventDefault();
    if (!categoryName.trim() || categoryBusy) return;
    setCategoryBusy(true); setCategoryError("");
    try {
      if (editingCategoryId != null) {
        await api.updateCategory(editingCategoryId, { name: categoryName.trim(), description: categoryDescription.trim() || null });
      } else {
        await api.createCategory({ name: categoryName.trim(), description: categoryDescription.trim() || null });
      }
      setCategoryName(""); setCategoryDescription(""); setEditingCategoryId(null);
      const data = await api.categories();
      setCategories(Array.isArray(data) ? data : data?.categories ?? []);
    } catch (err) { setCategoryError(err.message); }
    finally { setCategoryBusy(false); }
  }

  function beginEditCategory(category) {
    setEditingCategoryId(category.id);
    setCategoryName(category.name);
    setCategoryDescription(category.description || "");
    setCategoryError("");
  }

  async function removeCategory(category) {
    if (category.document_count > 0) {
      setCategoryError(`Cannot delete "${category.name}" while ${category.document_count} document(s) use it. Reassign those documents first.`);
      return;
    }
    if (!window.confirm(`Delete category "${category.name}"?`)) return;
    setCategoryBusy(true); setCategoryError("");
    try {
      await api.deleteCategory(category.id);
      const data = await api.categories();
      const next = Array.isArray(data) ? data : data?.categories ?? [];
      setCategories(next);
      if (String(selectedUploadCategory) === String(category.id)) {
        setSelectedUploadCategory(String(next.find((c) => c.name === "General")?.id ?? next[0]?.id ?? ""));
      }
      if (String(documentCategory) === String(category.id)) setDocumentCategory("all");
    } catch (err) { setCategoryError(err.message); }
    finally { setCategoryBusy(false); }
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
        <button className={tab === "upload" ? "nav active" : "nav"} onClick={() => selectTab("upload")}>
          <FileUp size={17} /> Upload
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
          {docs.map((doc, index) => {
            const source = doc.source || doc.name || "Untitled document";
            return (
              <button
                className="miniDoc miniDocButton"
                key={doc.source || doc.name || index}
                type="button"
                onClick={() => openDocumentDetails(source)}
                title={`View details for ${source}`}
                aria-label={`View details for ${source}`}
              >
                <FileText size={14} />
                <span>{source}</span>
              </button>
            );
          })}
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
          <strong>{tab === "chat" ? "Chat" : tab === "upload" ? "Upload" : "Documents"}</strong></div>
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

        {tab === "upload" ? (
          <section className="docpage">
            <div className="heading">
              <div>
                <h1>Upload documents</h1>
                <p>Add files or paste text to index them in your local knowledge base.</p>
              </div>
            </div>
            <div className="uploadSection">
              <label className="uploadCategorySelect">
                <span>Category for new uploads</span>
                <select value={selectedUploadCategory} onChange={(event) => setSelectedUploadCategory(event.target.value)} disabled={uploading}>
                  {categories.map((category) => <option key={category.id} value={String(category.id)}>{category.name}</option>)}
                </select>
                <small>New documents are assigned to this category after indexing. Existing categories are preserved when documents are re-indexed.</small>
              </label>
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
              <div style={{ border: "1px solid var(--line)", borderRadius: 10, padding: 14, background: "#fff", display: "grid", gap: 9 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <FileText size={17} color="#64748b" />
                  <b style={{ color: "#344154", fontSize: 13 }}>Paste text to upload</b>
                </div>
                <textarea
                  value={pastedText}
                  onChange={(event) => setPastedText(event.target.value)}
                  onKeyDown={(event) => {
                    if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
                      event.preventDefault();
                      uploadPastedText();
                    }
                  }}
                  placeholder="Click here and press Ctrl+V to paste text, or type directly…"
                  aria-label="Text to upload as a TXT document"
                  disabled={uploading}
                  style={{ width: "100%", minHeight: 132, resize: "vertical", boxSizing: "border-box", border: "1px solid #d6dce4", borderRadius: 8, padding: 11, color: "#344154", background: uploading ? "#f8fafc" : "#fff", font: "inherit", fontSize: 13, lineHeight: 1.55, outlineColor: "#94a3b8" }}
                />
                <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10, flexWrap: "wrap" }}>
                  <small style={{ color: "#8792a0", fontSize: 10 }}>A timestamped .txt filename is generated automatically. You can rename it after upload. Ctrl+Enter also uploads.</small>
                  <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                    <button className="textButton" type="button" onClick={() => setPastedText("")} disabled={uploading || !pastedText}>Clear</button>
                    <button className="primary" type="button" onClick={uploadPastedText} disabled={uploading || !pastedText.trim()}>
                      {uploadingPastedText ? <LoaderCircle className="spin" size={15} /> : <FileUp size={15} />}
                      Upload as TXT
                    </button>
                  </div>
                </div>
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
                    {item.status === "success" ? (
                      <button
                        type="button"
                        title={`View details for ${item.name}`}
                        onClick={() => openDocumentDetails(item.name)}
                        style={{
                          display: "inline",
                          padding: 0,
                          border: 0,
                          background: "transparent",
                          color: "var(--primary, #2563eb)",
                          font: "inherit",
                          fontWeight: 600,
                          textAlign: "left",
                          textDecoration: "underline",
                          textUnderlineOffset: 3,
                          cursor: "pointer",
                        }}
                      >
                        {item.name}
                      </button>
                    ) : (
                      <b title={item.name}>{item.name}</b>
                    )}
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
          </section>
        ) : tab === "docs" ? (
          <section className="docpage">
            <div className="heading">
              <div>
                <h1>Documents</h1>
                <p>Manage PDF, DOCX, TXT, and Markdown files indexed in your local knowledge base.</p>
              </div>
              <div className="documentHeaderActions">
                <button className="secondary" type="button" onClick={() => { setCategoryManagerOpen(true); setCategoryError(""); }}><Settings size={15} /> Manage categories</button>
                <button className="primary" onClick={() => selectTab("upload")}><FileUp size={16} /> Upload documents</button>
              </div>
            </div>
            <div className="stats">
              <div><small>Documents</small><b>{docs.length}</b></div>
              <div><small>Indexed chunks</small><b>{health?.chunks ?? "—"}</b></div>
            </div>
            <div className="contentKeywordSearch" style={{ margin: "12px 0", display: "grid", gap: "8px" }}>
              <label htmlFor="documentContentSearch"><b>Search inside documents</b></label>
              <div className="documentSearch" style={{ display: "flex", gap: "8px", alignItems: "center" }}>
                <Search size={16} />
                <input id="documentContentSearch" type="search" value={contentSearch}
                  onChange={(event) => setContentSearch(event.target.value)}
                  onKeyDown={(event) => { if (event.key === "Enter") searchDocumentContent(); }}
                  placeholder="Search document content, e.g. PowerShell…"
                  aria-label="Search inside document content" />
                <button type="button" className="secondary" onClick={searchDocumentContent}
                  disabled={contentSearchBusy || !contentSearch.trim()}>
                  {contentSearchBusy ? <LoaderCircle className="spin" size={15} /> : <Search size={15} />}
                  <span>Search</span>
                </button>
                {contentSearchResults !== null && <button type="button" onClick={clearContentSearch} aria-label="Clear content search" title="Clear content search"><X size={15} /></button>}
              </div>
              {contentSearchError && <small role="alert" className="errorText">{contentSearchError}</small>}
              {contentSearchResults !== null && !contentSearchError && (
                <small role="status">{contentSearchResults.length} document(s) contain “{contentSearch}”. Results also respect the filename, file type, and category filters below.</small>
              )}
            </div>
            <div className="documentListHeader">
              <div><h2>Indexed documents</h2><small>{documentSearch || documentType !== "all" || documentCategory !== "all" || contentSearchResults !== null ? `${visibleDocs.length} of ${docs.length} documents shown` : `${docs.length} ${docs.length === 1 ? "document" : "documents"} in your knowledge base`}</small></div>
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
                <span>Category</span>
                <select value={documentCategory} onChange={(event) => setDocumentCategory(event.target.value)} aria-label="Filter documents by category">
                  <option value="all">All categories</option>
                  {categories.map((category) => <option key={category.id} value={String(category.id)}>{category.name}</option>)}
                </select>
              </label>
              <label className="documentFilterSelect">
                <span>Sort by</span>
                <select value={documentSort} onChange={(event) => setDocumentSort(event.target.value)} aria-label="Sort documents">
                  <option value="name_asc">Filename (A–Z)</option>
                  <option value="name_desc">Filename (Z–A)</option>
                  <option value="modified_desc">Most recently modified</option>
                  <option value="modified_asc">Oldest modified</option>
                  <option value="created_desc">Newest created</option>
                  <option value="created_asc">Oldest created</option>
                  <option value="chunks_desc">Most chunks</option>
                  <option value="chunks_asc">Fewest chunks</option>
                </select>
              </label>
              {(documentSearch || documentType !== "all" || documentCategory !== "all" || documentSort !== "name_asc") &&
                <button className="clearDocumentFilters" type="button" onClick={() => { setDocumentSearch(""); setDocumentType("all"); setDocumentCategory("all"); setDocumentSort("name_asc"); clearContentSearch(); }}>Reset</button>}
            </div>
            {docs.length === 0 ? (
              <div className="emptyState"><FileText size={24} /><b>No documents yet</b><p>Upload a PDF, Word, text or Markdown file to build your knowledge base.</p></div>
            ) : visibleDocs.length === 0 ? (
              <div className="emptyState"><Search size={24} /><b>No matching documents</b><p>Try a different filename or file type, or reset the filters.</p><button className="secondary" type="button" onClick={() => { setDocumentSearch(""); setDocumentType("all"); setDocumentCategory("all"); setDocumentSort("name_asc"); }}>Clear filters</button></div>
            ) : (
              <div className="documentGrid">{visibleDocs.map((doc, index) => {
                const name = doc.source || doc.name || "Untitled document";
                return <article className="documentCard" key={name || index}>
                  <div className="documentMain"><span className="documentIcon"><FileText size={19} /></span><div className="documentName"><b title={name}>{name}</b><small>{doc.chunks ?? "—"} indexed chunks</small>{contentSearchResults !== null && contentSearchResults.find((result) => result.source === name) && <small>{contentSearchResults.find((result) => result.source === name).occurrence_count} keyword occurrence(s) · {contentSearchResults.find((result) => result.source === name).pages.length ? `Pages ${contentSearchResults.find((result) => result.source === name).pages.join(", ")}` : "Page not specified"}</small>}<span className="categoryPill">{doc.category_name || "General"}</span></div></div>
                  {contentSearchResults !== null && contentSearchResults.find((result) => result.source === name) && (
                    <div className="keywordMatchSnippets" style={{ gridColumn: "1 / -1", fontSize: "0.88em", opacity: 0.9 }}>
                      {contentSearchResults.find((result) => result.source === name).snippets.slice(0, 2).map((snippet, snippetIndex) => (
                        <p key={`${name}-snippet-${snippetIndex}`} style={{ margin: "4px 0" }}>
                          {snippet.page != null ? `Page ${snippet.page}: ` : ""}{snippet.text}
                        </p>
                      ))}
                    </div>
                  )}
                  <div className="documentActions">
                    <button className="download" type="button" onClick={() => renameDocument(name)}
                      title={`Rename ${name}`} aria-label={`Rename ${name}`}>
                      <Pencil size={15} /><span>Rename</span>
                    </button>
                    {name.toLowerCase().endsWith(".txt") && (
                      <button className="download" type="button" onClick={() => startEditingDocumentText(name)}
                        title={`Edit ${name}`} aria-label={`Edit ${name}`}
                        disabled={documentEditLoading || documentEditSaving}>
                        <Pencil size={15} /><span>Edit</span>
                      </button>
                    )}
                    <button className="download" type="button" onClick={() => openDocumentDetails(name)} title={`View details for ${name}`}>
                      <BookOpen size={15} /><span>Details</span>
                    </button>
                    { /\.(pdf|docx|txt|md)$/i.test(name) && <a className="download" href={api.documentDownloadUrl(name)} download={name} title={`Download ${name}`}><Download size={15} /><span>Download</span></a> }
                    <button className="delete" type="button" onClick={() => requestDocumentDelete(name)}
                      disabled={Boolean(deletingSource)} title={`Delete ${name}`}
                      aria-label={`Delete ${name}`}>
                      {deletingSource === name ? <LoaderCircle className="spin" size={15} /> : <Trash2 size={15} />}
                      <span>{deletingSource === name ? "Deleting…" : "Delete"}</span>
                    </button>
                  </div>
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
                  <button className="uploadPrompt" onClick={() => selectTab("upload")}>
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
                      <button
                        type="button"
                        onClick={() => openDocumentDetails(source)}
                        title={`View details for ${source}`}
                        style={{
                          display: "inline",
                          padding: 0,
                          border: 0,
                          background: "transparent",
                          color: "var(--primary, #2563eb)",
                          font: "inherit",
                          fontSize: 13,
                          fontWeight: 600,
                          textAlign: "left",
                          textDecoration: "underline",
                          textUnderlineOffset: 3,
                          cursor: "pointer",
                          marginBottom: 6,
                        }}
                      >
                        {source}
                      </button>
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

      {selectedDocument && (
        <div className="overlay documentDetailOverlay" onClick={closeDocumentDetails}>
          <div className="modal documentDetailModal" role="dialog" aria-modal="true"
            aria-labelledby="documentDetailTitle" onClick={(event) => event.stopPropagation()}>
            <div className="modalhead">
              <div><h2 id="documentDetailTitle">Document details</h2><p>{selectedDocument}</p></div>
              <button onClick={closeDocumentDetails} aria-label="Close document details"><X /></button>
            </div>
            <div className="documentDetailMeta">
              <div><small>File type</small><b>{selectedDocument.includes(".") ? selectedDocument.split(".").pop().toUpperCase() : "—"}</b></div>
              <div><small>Indexed chunks</small><b>{documentContent?.chunk_count ?? docs.find((doc) => (doc.source || doc.name) === selectedDocument)?.chunks ?? "—"}</b></div>
            </div>
            <div className="documentCategoryEditor">
              <label htmlFor="documentCategorySelect">Document category</label>
              <div>
                <select id="documentCategorySelect" value={documentCategoryDraft || String(docs.find((doc) => (doc.source || doc.name) === selectedDocument)?.category_id ?? "")}
                  onChange={(event) => setDocumentCategoryDraft(event.target.value)}>
                  {categories.map((category) => <option key={category.id} value={String(category.id)}>{category.name}</option>)}
                </select>
                <button className="secondary" type="button" disabled={categoryBusy || !documentCategoryDraft && !docs.find((doc) => (doc.source || doc.name) === selectedDocument)?.category_id}
                  onClick={async () => {
                    const doc = docs.find((item) => (item.source || item.name) === selectedDocument);
                    const nextId = documentCategoryDraft || String(doc?.category_id ?? "");
                    if (!nextId || String(doc?.category_id) === String(nextId)) return;
                    setCategoryBusy(true); setCategoryError("");
                    try {
                      await api.assignDocumentCategory(selectedDocument, nextId);
                      setDocumentCategoryDraft("");
                      await refresh();
                    } catch (err) { setCategoryError(err.message); }
                    finally { setCategoryBusy(false); }
                  }}>{categoryBusy ? "Saving…" : "Save category"}</button>
              </div>
              {categoryError && <small className="categoryInlineError">{categoryError}</small>}
            </div>
            <div className="documentDetailActions">
              <button className="secondary" type="button" onClick={() => renameDocument(selectedDocument)}>
                <Pencil size={15} /> Rename file
              </button>
              {selectedDocument.toLowerCase().endsWith(".txt") && (
                <button className="secondary" type="button" onClick={() => startEditingDocumentText(selectedDocument)}
                  title={`Edit ${selectedDocument}`} aria-label={`Edit ${selectedDocument}`}
                  disabled={documentEditLoading || documentEditSaving || documentEditMode}>
                  {documentEditLoading ? <LoaderCircle className="spin" size={15} /> : <Pencil size={15} />}
                  {documentEditLoading ? "Loading…" : documentEditMode ? "Editing…" : "Edit"}
                </button>
              )}
              <button className="primary" type="button" onClick={() => {
                const source = selectedDocument; closeDocumentDetails();
                useDocumentSuggestion(source, `Summarize the key points in ${source}.`);
              }}><Sparkles size={15} /> Summarize document</button>
              <button className="secondary" type="button" onClick={() => {
                const source = selectedDocument; closeDocumentDetails();
                useDocumentSuggestion(source, `What are the main topics and key information in ${source}?`);
              }}><MessageSquare size={15} /> Ask about document</button>
              <a className="download" href={api.documentDownloadUrl(selectedDocument)} download={selectedDocument}><Download size={15} /> Download original</a>
              <button className="delete" type="button" onClick={() => {
                const source = selectedDocument;
                closeDocumentDetails();
                requestDocumentDelete(source);
              }} disabled={Boolean(deletingSource)}>
                <Trash2 size={15} /> Delete document
              </button>
            </div>
            {documentEditError && <p className="documentPreviewError">{documentEditError}</p>}
            {documentEditMode ? (
              <section className="documentPreview" aria-label="Edit TXT document content">
                <div className="documentPreviewHeader">
                  <div><b>Edit TXT content</b><small>Save to update and re-index this TXT document.</small></div>
                </div>
                <div style={{ display: "flex", justifyContent: "flex-end", gap: 8, margin: "8px 0" }}>
                  <button className="secondary" type="button" onClick={cancelEditingDocumentText} disabled={documentEditSaving}>Cancel</button>
                  <button className="primary" type="button" onClick={saveDocumentText}
                    disabled={documentEditSaving || !documentEditText.trim()}>
                    {documentEditSaving ? "Saving and indexing…" : "Save changes"}
                  </button>
                </div>
                <textarea value={documentEditText}
                  onChange={(event) => setDocumentEditText(event.target.value)}
                  disabled={documentEditSaving} aria-label="TXT document content"
                  style={{ width: "100%", height: "min(38vh, 280px)", minHeight: 160, maxHeight: "45vh", resize: "vertical", boxSizing: "border-box", padding: 12, border: "1px solid var(--border, #d9dee7)", borderRadius: 8, background: "var(--panel, #fff)", color: "inherit", fontSize: 13, lineHeight: 1.45, fontFamily: "Consolas, 'Courier New', monospace" }} />
              </section>
            ) : (
              <>
            <div className="documentPreviewHeader">
              <div><b>Extracted content preview</b><small>Read-only view of the text indexed for this document</small></div>
              {documentContent && <span>{documentContent.chunks?.length ?? 0} chunks</span>}
            </div>
            <div className="documentPreview" aria-live="polite">
              {documentContentLoading ? (
                <p className="documentPreviewState"><LoaderCircle className="spin" size={17} /> Loading indexed content…</p>
              ) : documentContentError ? (
                <p className="documentPreviewError">{documentContentError}</p>
              ) : documentContent?.chunks?.length ? (
                documentContent.chunks.map((chunk, index) => {
                  const chunkText = getChunkText(chunk);
                  const page = chunk?.page ?? chunk?.page_number;
                  return <article className="previewChunk" key={chunk?.id || chunk?.chunk_id || `${selectedDocument}-${index}`}>
                    <div className="previewChunkHeader"><b>Chunk {index + 1}</b>{page != null && <span>Page {page}</span>}</div>
                    <p>{chunkText || "Text content is not available in the returned chunk fields."}</p>
                  </article>;
                })
              ) : documentContent ? (
                <p className="documentPreviewState">No indexed text chunks were returned for this document.</p>
              ) : (
                <p className="documentPreviewState">Document content has not been loaded.</p>
              )}
            </div>
              </>
            )}
            <div className="modalfoot">
              <button className="secondary" type="button" onClick={() => openDocumentDetails(selectedDocument)}><RefreshCw size={14} /> Refresh preview</button>
              <button className="primary" type="button" onClick={closeDocumentDetails}>Close</button>
            </div>
          </div>
        </div>
      )}

      {successNotice && (
        <div className="successToast" role="status" aria-live="polite">
          <CheckCircle2 size={16} />
          <span>{successNotice}</span>
          <button type="button" onClick={() => setSuccessNotice("")} aria-label="Dismiss success message"><X size={15} /></button>
        </div>
      )}

      {deleteTarget && (
        <div className="overlay deleteConfirmOverlay" onClick={() => !deletingSource && setDeleteTarget(null)}>
          <div className="modal deleteConfirmModal" role="alertdialog" aria-modal="true"
            aria-labelledby="deleteDocumentTitle" aria-describedby="deleteDocumentDescription"
            onClick={(event) => event.stopPropagation()}>
            <div className="modalhead">
              <div><h2 id="deleteDocumentTitle">Delete document?</h2><p>This action cannot be undone.</p></div>
              <button type="button" onClick={() => setDeleteTarget(null)} disabled={Boolean(deletingSource)}
                aria-label="Close delete confirmation"><X /></button>
            </div>
            <div className="deleteConfirmBody">
              <b>{deleteTarget}</b>
              <p id="deleteDocumentDescription">
                This permanently removes the document's indexed content and the original uploaded file
                from your local knowledge base.
              </p>
            </div>
            <div className="modalfoot">
              <button className="secondary" type="button" onClick={() => setDeleteTarget(null)} disabled={Boolean(deletingSource)}>Cancel</button>
              <button className="deleteConfirmButton" type="button" onClick={confirmDocumentDelete} disabled={Boolean(deletingSource)}>
                {deletingSource ? <><LoaderCircle className="spin" size={15} /> Deleting…</> : <><Trash2 size={15} /> Delete document</>}
              </button>
            </div>
          </div>
        </div>
      )}

      {categoryManagerOpen && (
        <div className="overlay categoryManagerOverlay" onClick={() => !categoryBusy && setCategoryManagerOpen(false)}>
          <div className="modal categoryManagerModal" role="dialog" aria-modal="true" aria-labelledby="categoryManagerTitle"
            onClick={(event) => event.stopPropagation()}>
            <div className="modalhead">
              <div><h2 id="categoryManagerTitle">Manage document categories</h2><p>Each document has exactly one category. Categories in use cannot be deleted.</p></div>
              <button type="button" onClick={() => setCategoryManagerOpen(false)} disabled={categoryBusy} aria-label="Close category manager"><X /></button>
            </div>
            <form onSubmit={saveCategory} className="categoryForm">
              <label>{editingCategoryId == null ? "New category name" : "Rename category"}
                <input value={categoryName} onChange={(event) => setCategoryName(event.target.value)} maxLength={100} required placeholder="e.g. Research" />
              </label>
              <label>Description (optional)
                <input value={categoryDescription} onChange={(event) => setCategoryDescription(event.target.value)} maxLength={500} placeholder="Brief description" />
              </label>
              <div className="modalfoot">
                {editingCategoryId != null && <button className="secondary" type="button" onClick={() => { setEditingCategoryId(null); setCategoryName(""); setCategoryDescription(""); }}>Cancel edit</button>}
                <button className="primary" type="submit" disabled={categoryBusy || !categoryName.trim()}>{categoryBusy ? "Saving…" : editingCategoryId == null ? "Add category" : "Save changes"}</button>
              </div>
            </form>
            {categoryError && <p className="categoryManagerError" role="alert">{categoryError}</p>}
            <div className="categoryManagerList">
              {categories.map((category) => (
                <div className="categoryManagerItem" key={category.id}>
                  <div><b>{category.name}</b><small>{category.description || "No description"} · {category.document_count ?? 0} document(s)</small></div>
                  <div>
                    <button type="button" className="iconButton" title={`Edit ${category.name}`} onClick={() => beginEditCategory(category)}><Pencil size={15} /></button>
                    <button type="button" className="iconButton" title={`Delete ${category.name}`} disabled={categoryBusy || Number(category.document_count) > 0} onClick={() => removeCategory(category)}><Trash2 size={15} /></button>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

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
