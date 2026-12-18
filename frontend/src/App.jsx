import React, { useEffect, useRef, useState } from "react";
import {
  Sparkles, Send, FileUp, FileText, Download, Trash2, RefreshCw,
  Settings, MessageSquare, Plus, Activity, BookOpen, LoaderCircle, X,
  Pencil, Menu, MoreVertical, CheckCircle2, AlertCircle, File, Search,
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
  let codeLines = [];
  let codeLanguage = "";
  let inCodeBlock = false;
  let tableRows = [];
  let inTable = false;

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

  const flushCode = () => {
    if (!codeLines.length) return;
    blocks.push(<pre key={`code-${blocks.length}`}><code data-language={codeLanguage || undefined}>{codeLines.join("\n")}</code></pre>);
    codeLines = [];
    codeLanguage = "";
  };

  const parseTableRow = (line) => line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((cell) => cell.trim());
  const isTableDivider = (line) => /^\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?$/.test(line.trim());
  const flushTable = () => {
    if (!tableRows.length) return;
    const [header, ...rows] = tableRows;
    blocks.push(
      <div className="markdownTableWrap" key={`table-${blocks.length}`}>
        <table>
          <thead><tr>{header.map((cell, index) => <th key={index}>{renderInlineMarkdown(cell, `th-${blocks.length}-${index}`)}</th>)}</tr></thead>
          <tbody>{rows.map((row, rowIndex) => <tr key={rowIndex}>{header.map((_, columnIndex) => <td key={columnIndex}>{renderInlineMarkdown(row[columnIndex] || "", `td-${blocks.length}-${rowIndex}-${columnIndex}`)}</td>)}</tr>)}</tbody>
        </table>
      </div>
    );
    tableRows = [];
  };

  for (let lineIndex = 0; lineIndex < lines.length; lineIndex += 1) {
    const line = lines[lineIndex];
    const trimmed = line.trim();

    if (trimmed.startsWith("```")) {
      if (inCodeBlock) {
        flushCode();
        inCodeBlock = false;
      } else {
        flushParagraph(); flushList(); flushQuote(); flushTable();
        inTable = false;
        inCodeBlock = true;
        codeLanguage = trimmed.slice(3).trim();
      }
      continue;
    }
    if (inCodeBlock) {
      codeLines.push(line);
      continue;
    }
    if (inTable) {
      if (trimmed.includes("|")) {
        tableRows.push(parseTableRow(trimmed));
        continue;
      }
      flushTable();
      inTable = false;
    }
    if (trimmed.includes("|") && isTableDivider(lines[lineIndex + 1] || "")) {
      flushParagraph(); flushList(); flushQuote();
      tableRows = [parseTableRow(trimmed)];
      inTable = true;
      lineIndex += 1;
      continue;
    }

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
  }

  flushParagraph();
  flushList();
  flushQuote();
  if (inCodeBlock) flushCode();
  if (inTable) flushTable();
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

const CHAT_TASKS = {
  summarize: {
    label: "Summarize & Extract Key Points",
    intent: "Summarize the available evidence in the selected document scope. Identify important findings and facts, key figures, risks, and recommendations where supported. Finish with concise bullet points. Cite available sources and state clearly when information is not supported.",
  },
  find: {
    label: "Find Specific Information",
    intent: "Locate the requested facts, dates, figures, terms, and relevant evidence in the selected document scope. Include concise supporting passages and source/page references where available. If the documents do not support an answer, say so.",
  },
  analyze: {
    label: "Analyze & Explain",
    intent: "Explain requested concepts, compare information, and analyze findings and implications using evidence from the selected document scope. Cite available sources and say when the evidence is insufficient.",
  },
};

function visibleChatQuestion(content) {
  return String(content ?? "").split("\n\n[Chat task intent: ")[0];
}

export default function App() {
  const [health, setHealth] = useState(null);
  const [docs, setDocs] = useState([]);
  const [categories, setCategories] = useState([]);
  const [selectedUploadCategory, setSelectedUploadCategory] = useState("");
  const [createdDocumentCategory, setCreatedDocumentCategory] = useState("");
  const [categoriesLoading, setCategoriesLoading] = useState(true);
  const [categoryLoadError, setCategoryLoadError] = useState("");
  const [createdDocumentTitle, setCreatedDocumentTitle] = useState("");
  const [createdDocumentText, setCreatedDocumentText] = useState("");
  const [createdDocumentSaving, setCreatedDocumentSaving] = useState(false);
  const [createdDocumentProgress, setCreatedDocumentProgress] = useState("");
  const [createdDocumentError, setCreatedDocumentError] = useState("");
  const [createdDocumentSuccess, setCreatedDocumentSuccess] = useState(null);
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
  const [selectedChatTask, setSelectedChatTask] = useState("");
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadItems, setUploadItems] = useState([]);
  const [pastedText, setPastedText] = useState("");
  const [dragActive, setDragActive] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [error, setError] = useState("");
  const [tab, setTab] = useState("home");
  const [settings, setSettings] = useState(false);
  const [topK, setTopK] = useState(5);
  const [threshold, setThreshold] = useState(0.3);
  const [historyLoading, setHistoryLoading] = useState(false);
  // Empty string means search across the entire indexed knowledge base.
  const [selectedSource, setSelectedSource] = useState("");
  const [recentlyUploadedSources, setRecentlyUploadedSources] = useState([]);
  // Document-library filters are display-only; they do not change chat retrieval scope.
  const [documentSearch, setDocumentSearch] = useState("");
  const [contentSearchResults, setContentSearchResults] = useState(null);
  const [contentSearchBusy, setContentSearchBusy] = useState(false);
  const [contentSearchError, setContentSearchError] = useState("");
  const [documentType, setDocumentType] = useState("all");
  const [documentSort, setDocumentSort] = useState("relevance");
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
  const contentSearchRequestRef = useRef(0);
  const createdTextSaveRef = useRef(false);

  const filteredDocs = docs
    .filter((doc) => {
      const name = String(doc.source || doc.name || "Untitled document");
      const extension = name.includes(".") ? name.split(".").pop().toLowerCase() : "";
      const matchesType = documentType === "all" || extension === documentType;
      const matchesCategory = documentCategory === "all" || String(doc.category_id) === String(documentCategory);
      return matchesType && matchesCategory;
    });

  const contentResultsBySource = new Map(
    (Array.isArray(contentSearchResults) ? contentSearchResults : []).map((result) => [result.source, result])
  );
  const mergedDocsBySource = new Map(filteredDocs.map((doc) => [String(doc.source || doc.name || "Untitled document"), doc]));
  if (documentCategory === "all") {
    for (const result of Array.isArray(contentSearchResults) ? contentSearchResults : []) {
      const source = String(result.source || "");
      const extension = source.includes(".") ? source.split(".").pop().toLowerCase() : "";
      if (source && !mergedDocsBySource.has(source) && (documentType === "all" || extension === documentType)) {
        mergedDocsBySource.set(source, { source, chunks: result.matching_chunks, category_name: "General" });
      }
    }
  }
  const searchTerm = documentSearch.trim();
  const normalizedSearchTerm = searchTerm.toLocaleLowerCase();
  const visibleDocs = Array.from(mergedDocsBySource.values())
    .filter((doc) => {
      const name = String(doc.source || doc.name || "Untitled document");
      return !normalizedSearchTerm || name.toLocaleLowerCase().includes(normalizedSearchTerm) || contentResultsBySource.has(name);
    })
    .slice();

  if (documentSort === "relevance" && normalizedSearchTerm) {
    visibleDocs.sort((a, b) => {
      const nameA = String(a.source || a.name || "Untitled document");
      const nameB = String(b.source || b.name || "Untitled document");
      const lowerA = nameA.toLocaleLowerCase();
      const lowerB = nameB.toLocaleLowerCase();
      const rank = (name, lower) => lower === normalizedSearchTerm ? 0 : lower.startsWith(normalizedSearchTerm) ? 1 : lower.includes(normalizedSearchTerm) ? 2 : 3;
      const rankA = rank(nameA, lowerA);
      const rankB = rank(nameB, lowerB);
      if (rankA !== rankB) return rankA - rankB;
      if (rankA === 3) {
        const resultA = contentResultsBySource.get(nameA) || {};
        const resultB = contentResultsBySource.get(nameB) || {};
        const occurrenceDelta = Number(resultB.occurrence_count || 0) - Number(resultA.occurrence_count || 0);
        if (occurrenceDelta) return occurrenceDelta;
        const chunksDelta = Number(resultB.matching_chunks || 0) - Number(resultA.matching_chunks || 0);
        if (chunksDelta) return chunksDelta;
      }
      return nameA.localeCompare(nameB, undefined, { sensitivity: "base" });
    });
  } else {
    visibleDocs.sort((a, b) => {
      const nameA = String(a.source || a.name || "Untitled document");
      const nameB = String(b.source || b.name || "Untitled document");
      if (documentSort === "updated") {
        const dateDelta = new Date(b.updated_at || 0).getTime() - new Date(a.updated_at || 0).getTime();
        if (dateDelta) return dateDelta;
      } else if (documentSort === "created") {
        const dateDelta = new Date(b.created_at || 0).getTime() - new Date(a.created_at || 0).getTime();
        if (dateDelta) return dateDelta;
      }
      return nameA.localeCompare(nameB, undefined, { sensitivity: "base" });
    });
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
      const defaultCategoryId = String(nextCategories.find((c) => c.name === "General")?.id ?? nextCategories[0]?.id ?? "");
      setSelectedUploadCategory((current) => current || defaultCategoryId);
      setCreatedDocumentCategory((current) => nextCategories.some((category) => String(category.id) === String(current))
        ? current
        : defaultCategoryId);
      setCategoriesLoading(false);
      setCategoryLoadError("");
      setConversations(Array.isArray(conversationData) ? conversationData : conversationData?.conversations ?? []);
      setError("");
    } catch (err) {
      setHealth(null);
      setCategoriesLoading(false);
      setCategoryLoadError(`Could not load document categories: ${err.message}`);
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
    const query = documentSearch.trim();
    const requestId = ++contentSearchRequestRef.current;
    if (!query) {
      setContentSearchResults(null);
      setContentSearchError("");
      setContentSearchBusy(false);
      return undefined;
    }

    setContentSearchResults(null);
    setContentSearchError("");
    setContentSearchBusy(true);
    const timer = window.setTimeout(async () => {
      try {
        const response = await api.searchDocumentContent(query);
        if (requestId === contentSearchRequestRef.current) {
          setContentSearchResults(Array.isArray(response?.results) ? response.results : []);
        }
      } catch (err) {
        if (requestId === contentSearchRequestRef.current) {
          setContentSearchResults([]);
          setContentSearchError(`Content search failed: ${err.message}`);
        }
      } finally {
        if (requestId === contentSearchRequestRef.current) setContentSearchBusy(false);
      }
    }, 400);

    return () => {
      window.clearTimeout(timer);
      if (requestId === contentSearchRequestRef.current) contentSearchRequestRef.current += 1;
    };
  }, [documentSearch, documentCategory, documentType]);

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
        content: m.role === "user" ? visibleChatQuestion(m.content) : m.content,
        sources: Array.isArray(m.sources) ? m.sources : [],
      })));
      setSelectedChatTask("");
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
    setSelectedChatTask("");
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

  async function uploadPastedText(options = {}) {
    const dedicated = Boolean(options.dedicated);
    const content = dedicated ? options.content : pastedText;
    if (!content.trim()) {
      if (dedicated) setCreatedDocumentError("Enter document content before saving.");
      else setError("Please paste or type some text before uploading.");
      return;
    }
    if (uploading) {
      if (dedicated) setCreatedDocumentError("Another upload is already in progress. Please wait for it to finish.");
      else setError("Another upload is already in progress. Please wait for it to finish.");
      return;
    }

    const now = new Date();
    const pad = (value, length = 2) => String(value).padStart(length, "0");
    const filename = options.filename || `Pasted_Text_${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}_${pad(now.getHours())}${pad(now.getMinutes())}${pad(now.getSeconds())}_${pad(now.getMilliseconds(), 3)}.txt`;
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
    if (!dedicated) setPastedText("");
    else setCreatedDocumentProgress("Preparing your text document…");

    try {
      const result = await api.upload(file, {
        onProgress: (progress) => {
          if (dedicated) setCreatedDocumentProgress(`Uploading document… ${progress}%`);
          setUploadItems((current) => current.map((entry) => entry.id === itemId
            ? { ...entry, status: "uploading", progress, message: `Uploading text… ${progress}%` }
            : entry));
        },
        onUploadComplete: () => {
          if (dedicated) setCreatedDocumentProgress("Upload complete. Indexing document…");
          setUploadItems((current) => current.map((entry) => entry.id === itemId
            ? { ...entry, status: "indexing", progress: 100, message: "Upload complete · indexing document…" }
            : entry));
        },
      });

      const name = result?.source || filename;
      let categoryMessage = "";
      const categoryId = dedicated ? options.categoryId : selectedUploadCategory;
      if (categoryId) {
        try {
          await api.assignDocumentCategory(name, categoryId);
          const categoryLabel = categories.find((category) => String(category.id) === String(categoryId))?.name;
          categoryMessage = categoryLabel ? ` · ${categoryLabel}` : "";
        } catch (categoryErr) {
          categoryMessage = ` · category assignment failed: ${categoryErr.message}`;
        }
      }

      const chunks = result?.chunks_created ?? result?.chunks;
      setUploadItems((current) => current.map((entry) => entry.id === itemId
        ? { ...entry, name, status: "success", progress: 100, message: `${chunks != null ? `Indexed successfully · ${chunks} chunks` : "Uploaded successfully"}${categoryMessage}` }
        : entry));
      await refresh();
      if (dedicated) {
        setCreatedDocumentSuccess({ source: name, message: `“${name}” indexed successfully${chunks != null ? ` · ${chunks} chunks` : ""}${categoryMessage}.` });
        setCreatedDocumentProgress("");
      } else {
        setRecentlyUploadedSources([name]);
        setTab("chat");
        setMobileNavOpen(false);
        setMessages((previous) => [...previous, {
          role: "assistant",
          content: `Uploaded and indexed: ${name}${chunks != null ? ` (${chunks} chunks)` : ""}`,
        }]);
      }
    } catch (err) {
      const message = err?.message || "Text upload failed for an unknown reason.";
      setUploadItems((current) => current.map((entry) => entry.id === itemId
        ? { ...entry, status: "error", message }
        : entry));
      if (dedicated) {
        setCreatedDocumentError(`Could not save and index the text document: ${message}`);
        setCreatedDocumentProgress("");
      } else setError(`Text upload failed: ${message}`);
    } finally {
      setUploading(false);
    }
  }

  async function saveCreatedTextDocument() {
    const title = createdDocumentTitle.trim();
    const content = createdDocumentText;
    if (createdTextSaveRef.current || createdDocumentSaving || uploading) return;
    if (!title) { setCreatedDocumentError("Enter a document title."); return; }
    if (!content.trim()) { setCreatedDocumentError("Enter document content before saving."); return; }
    if (categoriesLoading) { setCreatedDocumentError("Document categories are still loading. Please wait."); return; }
    if (categoryLoadError) { setCreatedDocumentError(categoryLoadError); return; }
    if (!createdDocumentCategory || !categories.some((category) => String(category.id) === String(createdDocumentCategory))) {
      setCreatedDocumentError("Select an available document category.");
      return;
    }

    const safeTitle = title.replace(/[<>:"/\\|?*\x00-\x1F]/g, "_").replace(/[. ]+$/g, "").trim();
    if (!safeTitle) { setCreatedDocumentError("The title does not contain a valid filename."); return; }
    const filename = `${safeTitle.replace(/\.txt$/i, "")}.txt`;
    if (docs.some((doc) => String(doc.source || doc.name || "").toLocaleLowerCase() === filename.toLocaleLowerCase())) {
      setCreatedDocumentError(`A document named “${filename}” already exists. Choose a different title.`);
      return;
    }

    createdTextSaveRef.current = true;
    setCreatedDocumentSaving(true);
    setCreatedDocumentError("");
    setCreatedDocumentSuccess(null);
    try {
      await uploadPastedText({ dedicated: true, content, filename, categoryId: createdDocumentCategory });
    } finally {
      createdTextSaveRef.current = false;
      setCreatedDocumentSaving(false);
    }
  }

  async function ask() {
    const typedQuestion = text.trim();
    if (busy) return;
    if (!typedQuestion && selectedChatTask !== "summarize") {
      setError(selectedChatTask === "find"
        ? "Enter the information you want to find."
        : selectedChatTask === "analyze"
          ? "Enter what you want analyzed or explained."
          : "Enter a question about your documents.");
      return;
    }
    const visibleQuestion = typedQuestion || (selectedSource ? `Summarize ${selectedSource}.` : "Summarize the selected documents.");
    const task = CHAT_TASKS[selectedChatTask];
    const question = task
      ? `${visibleQuestion}\n\n[Chat task intent: ${task.intent}]`
      : visibleQuestion;
    setText("");
    setError("");
    setMessages((prev) => [...prev, { role: "user", content: visibleQuestion }]);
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
  function openSearch() { selectTab("docs"); }
  function invalidateContentSearch() {
    contentSearchRequestRef.current += 1;
    setContentSearchResults(null);
    setContentSearchError("");
    setContentSearchBusy(Boolean(documentSearch.trim()));
  }
  function updateDocumentSearch(value) {
    invalidateContentSearch();
    setContentSearchBusy(Boolean(value.trim()));
    setDocumentSearch(value);
  }
  function updateDocumentCategory(value) {
    invalidateContentSearch();
    setDocumentCategory(value);
  }
  function updateDocumentType(value) {
    invalidateContentSearch();
    setDocumentType(value);
  }
  function selectChatTask(taskKey) {
    setSelectedChatTask(taskKey);
    setText("");
    setError("");
  }
  const pageTitle = ({ home: "Home", chat: "General AI Chat", upload: "Upload Documents", createText: "Create Text Documents", docs: "Search Documents", favorites: "Favorites" })[tab] || "Home";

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
        <button className={tab === "home" ? "nav active" : "nav"} onClick={() => selectTab("home")}>
          <Sparkles size={17} /> Home
        </button>
        <button className={tab === "docs" ? "nav active" : "nav"} onClick={openSearch}>
          <Search size={17} /> Search Documents
        </button>
        <button className={tab === "chat" ? "nav active" : "nav"} onClick={() => selectTab("chat")}>
          <MessageSquare size={17} /> Chat
        </button>
        <button className={tab === "createText" ? "nav active" : "nav"} onClick={() => selectTab("createText")}>
          <FileText size={17} /> Create Text Documents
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
          <strong>{pageTitle}</strong></div>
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

        {tab === "home" ? (
          <section className="homePage">
            <div className="homeIntro">
              <span className="homeEyebrow">LOCAL DOCUMENT INTELLIGENCE</span>
              <h1>What would you like to do?</h1>
              <p>Search your knowledge base, add documents, or ask a question.</p>
            </div>
            <div className="taskGrid">
              <button className="taskCard" onClick={openSearch}>
                <span className="taskIcon"><Search size={20} /></span>
                <span><b>Search Documents</b><small>Find information across your indexed files.</small></span>
              </button>
              <button className="taskCard" onClick={() => selectTab("upload")}>
                <span className="taskIcon"><FileUp size={20} /></span>
                <span><b>Upload Documents</b><small>Add PDF, DOCX, TXT, or Markdown files.</small></span>
              </button>
              <button className="taskCard" onClick={() => selectTab("createText")}>
                <span className="taskIcon"><FileText size={20} /></span>
                <span><b>Create Text Documents</b><small>Write or paste text and index it as a TXT document.</small></span>
              </button>
              <button className="taskCard" onClick={() => selectTab("chat")}>
                <span className="taskIcon"><MessageSquare size={20} /></span>
                <span><b>General AI Chat</b><small>Ask questions in the existing document grounded chat.</small></span>
              </button>
            </div>
            <div className="homeStatus"><i className={health?.status === "ok" ? "dot online" : "dot"} />{health?.status === "ok" ? "Backend connected" : "Backend offline"}<span>{docs.length} indexed {docs.length === 1 ? "document" : "documents"}</span></div>
          </section>
        ) : tab === "createText" ? (
          <section className="docpage createTextPage">
            <div className="heading createTextHeading">
              <div><h1>Create Text Document</h1><p>Write or paste content, choose a category, and add it to your indexed documents.</p></div>
              <button type="button" className="secondary" onClick={() => selectTab("home")}>Back to Home</button>
            </div>
            <div className="createTextForm">
              <label className="createTextField">
                <span>Document title</span>
                <input type="text" value={createdDocumentTitle} onChange={(event) => { setCreatedDocumentTitle(event.target.value); setCreatedDocumentError(""); setCreatedDocumentSuccess(null); }} placeholder="e.g. Meeting Notes" disabled={createdDocumentSaving} />
                <small>The document will be saved with a .txt extension.</small>
              </label>
              <label className="createTextField">
                <span>Document content</span>
                <textarea value={createdDocumentText} onChange={(event) => { setCreatedDocumentText(event.target.value); setCreatedDocumentError(""); setCreatedDocumentSuccess(null); }} placeholder="Type or paste your text here…" disabled={createdDocumentSaving} />
              </label>
              <label className="createTextField">
                <span>Category</span>
                <select value={createdDocumentCategory} onChange={(event) => setCreatedDocumentCategory(event.target.value)} disabled={categoriesLoading || Boolean(categoryLoadError) || createdDocumentSaving}>
                  {categoriesLoading ? <option value="">Loading categories…</option> : categories.length === 0 ? <option value="">No categories available</option> : categories.map((category) => <option key={category.id} value={String(category.id)}>{category.name}</option>)}
                </select>
                {categoryLoadError ? <small className="createTextError">{categoryLoadError} <button type="button" className="textButton" onClick={refresh}>Retry</button></small> : categoriesLoading ? <small>Loading your document categories…</small> : <small>General is selected by default when available.</small>}
              </label>
              {createdDocumentError && <p className="createTextError" role="alert">{createdDocumentError}</p>}
              {createdDocumentSaving && <p className="createTextProgress" role="status"><LoaderCircle className="spin" size={16} /> {createdDocumentProgress || "Saving and indexing document…"}</p>}
              {createdDocumentSuccess && <div className="createTextSuccess" role="status"><CheckCircle2 size={17} /><span>{createdDocumentSuccess.message}</span><button type="button" className="textButton" onClick={() => openDocumentDetails(createdDocumentSuccess.source)}>Open document</button></div>}
              <div className="createTextActions">
                <button type="button" className="secondary" disabled={createdDocumentSaving || (!createdDocumentTitle && !createdDocumentText && !createdDocumentError && !createdDocumentSuccess)} onClick={() => { setCreatedDocumentTitle(""); setCreatedDocumentText(""); setCreatedDocumentError(""); setCreatedDocumentSuccess(null); setCreatedDocumentProgress(""); }}>Clear</button>
                <button type="button" className="primary" onClick={saveCreatedTextDocument} disabled={createdDocumentSaving || uploading || categoriesLoading || Boolean(categoryLoadError)}>
                  {createdDocumentSaving ? <><LoaderCircle className="spin" size={15} /> Saving &amp; indexing…</> : "Save & Index Document"}
                </button>
              </div>
            </div>
          </section>
        ) : tab === "favorites" ? (
          <section className="docpage favoritesPage">
            <div className="heading"><div><h1>Favorites</h1><p>Favorite documents will appear here.</p></div></div>
            <div className="emptyState"><FileText size={24} /><b>No favorites yet</b><p>Document favorites are not available in this version.</p><button className="secondary" onClick={() => selectTab("docs")}>Browse documents</button></div>
          </section>
        ) : tab === "upload" ? (
          <section className="docpage">
            <div className="heading">
              <div>
                <h1>Upload documents</h1>
                <p>Add files to index them in your local knowledge base.</p>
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
          <section className="docpage searchWorkspace">
            <div className="workspaceHeader">
              <div><h1>Search &amp; Documents</h1><p>Find documents by filename or indexed content, then open or manage them.</p></div>
            </div>
            <label className="unifiedSearch" htmlFor="unifiedDocumentSearch">
              <Search size={18} />
              <input id="unifiedDocumentSearch" type="search" value={documentSearch}
              onChange={(event) => updateDocumentSearch(event.target.value)}
                placeholder="Search filenames and document content…" aria-label="Search filenames and document content" />
              {contentSearchBusy && <LoaderCircle className="spin" size={16} aria-label="Searching document content" />}
              {documentSearch && <button type="button" onClick={() => updateDocumentSearch("")} aria-label="Clear search" title="Clear search"><X size={16} /></button>}
            </label>
            {contentSearchError && <small role="alert" className="errorText workspaceError">{contentSearchError}</small>}
            <div className="quickFilters" aria-label="Filter by category">
              <button type="button" className={documentCategory === "all" ? "quickFilter active" : "quickFilter"} onClick={() => updateDocumentCategory("all")}>All categories</button>
              {categories.map((category) => <button type="button" key={category.id}
                className={String(documentCategory) === String(category.id) ? "quickFilter active" : "quickFilter"}
                onClick={() => updateDocumentCategory(String(category.id))}>{category.name}</button>)}
            </div>
            <details className="advancedFilters">
              <summary>Advanced filters and sorting</summary>
              <div className="advancedFilterControls">
                <label className="documentFilterSelect"><span>File type</span>
                  <select value={documentType} onChange={(event) => updateDocumentType(event.target.value)} aria-label="Filter documents by file type">
                    <option value="all">All types</option><option value="pdf">PDF</option><option value="docx">DOCX</option><option value="txt">TXT</option><option value="md">Markdown</option>
                  </select>
                </label>
                <label className="documentFilterSelect"><span>Sort by</span>
                  <select value={documentSort} onChange={(event) => setDocumentSort(event.target.value)} aria-label="Sort documents">
                    <option value="relevance">Relevance</option><option value="name">Filename A–Z</option><option value="updated">Recently updated</option><option value="created">Recently added</option>
                  </select>
                </label>
                {(documentType !== "all" || documentSort !== "relevance") && <button className="clearDocumentFilters" type="button" onClick={() => { setDocumentType("all"); setDocumentSort("relevance"); }}>Reset advanced filters</button>}
              </div>
            </details>
            <div className="documentListHeader workspaceListHeader">
              <div><h2>Documents</h2><small>{visibleDocs.length} of {docs.length} indexed {docs.length === 1 ? "document" : "documents"}</small></div>
              <button className="iconButton" onClick={refresh} title="Refresh documents" aria-label="Refresh documents"><RefreshCw size={16} /></button>
            </div>
            {docs.length === 0 ? (
              <div className="emptyState"><FileText size={24} /><b>No documents yet</b><p>Upload a PDF, Word, text or Markdown file to build your knowledge base.</p></div>
            ) : visibleDocs.length === 0 && contentSearchBusy ? (
              <div className="searchStatus"><LoaderCircle className="spin" size={16} /> Searching filenames and document content…</div>
            ) : visibleDocs.length === 0 ? (
              <div className="emptyState"><Search size={24} /><b>No matching documents</b><p>Try a different search or filter.</p></div>
            ) : (
              <div className="compactDocumentList">{visibleDocs.map((doc) => {
                const name = doc.source || doc.name || "Untitled document";
                const match = contentResultsBySource.get(name);
                const filenameMatched = Boolean(normalizedSearchTerm && name.toLocaleLowerCase().includes(normalizedSearchTerm));
                const extension = name.includes(".") ? name.split(".").pop().toUpperCase() : "FILE";
                return <article className="compactDocumentRow" key={name}>
                  <button className="compactDocumentOpen" type="button" onClick={() => openDocumentDetails(name)} title={`View details for ${name}`}>
                    <span className="compactFileIcon"><FileText size={17} /></span>
                    <span className="compactDocumentInfo"><b title={name}>{name}</b><small>{extension} <span>·</span> {doc.category_name || "General"}</small></span>
                  </button>
                  {searchTerm && <span className="matchBadges">
                    {filenameMatched && match ? <span className="matchBadge both">Filename + content</span> : filenameMatched ? <span className="matchBadge">Filename</span> : match ? <span className="matchBadge content">Content</span> : null}
                  </span>}
                  <details className="docActionMenu">
                    <summary aria-label={`Actions for ${name}`} title="Document actions"><MoreVertical size={17} /></summary>
                    <div className="docActionMenuItems">
                      <button type="button" onClick={() => renameDocument(name)}><Pencil size={14} /> Rename</button>
                      {name.toLowerCase().endsWith(".txt") && <button type="button" onClick={() => startEditingDocumentText(name)} disabled={documentEditLoading || documentEditSaving}><Pencil size={14} /> Edit text</button>}
                      <button type="button" onClick={() => openDocumentDetails(name)}><BookOpen size={14} /> Details</button>
                      { /\.(pdf|docx|txt|md)$/i.test(name) && <a href={api.documentDownloadUrl(name)} download={name}><Download size={14} /> Download</a> }
                      <button type="button" className="menuDelete" onClick={() => requestDocumentDelete(name)} disabled={Boolean(deletingSource)}><Trash2 size={14} /> {deletingSource === name ? "Deleting…" : "Delete"}</button>
                    </div>
                  </details>
                  {match && <div className="contentMatchDetails"><small>{match.occurrence_count} occurrence(s) in {match.matching_chunks} matching chunk(s){match.pages?.length ? ` · Pages ${match.pages.join(", ")}` : ""}</small>
                    {(match.snippets || []).slice(0, 3).map((snippet, index) => <p key={`${name}-snippet-${index}`}>{snippet.page != null ? <b>Page {snippet.page}: </b> : null}{snippet.text}</p>)}
                  </div>}
                </article>;
              })}</div>
            )}
          </section>
        ) : (
          <section className="chat">
            <div className="chatToolbar">
              <span>{currentConversationId ? (conversations.find((conversation) => conversation.id === currentConversationId)?.title || "Conversation") : "New conversation"}</span>
              <div>
                <button type="button" className="secondary" onClick={startNewChat} disabled={busy}><Plus size={15} /> New Chat</button>
                <button type="button" className="secondary chatHistoryShortcut" onClick={() => setMobileNavOpen(true)}><MessageSquare size={15} /> History</button>
              </div>
            </div>
            <div className="scroll" ref={scrollRef}>
              {!messages.length ? (
                <div className="welcome chatWelcome">
                  <div className="welicon"><Sparkles /></div>
                  <span className="chatEyebrow">GENERAL AI CHAT</span>
                  <h1>Ask your documents.</h1>
                  <p>Choose a starting point. Responses use your selected document scope and cite available evidence.</p>
                  <div className="chatTaskGrid">
                    <button type="button" className={selectedChatTask === "summarize" ? "chatTaskCard selected" : "chatTaskCard"} aria-pressed={selectedChatTask === "summarize"} onClick={() => selectChatTask("summarize")}>
                      <span className="chatTaskIcon"><BookOpen size={18} /></span>
                      <span><b>Summarize &amp; Extract Key Points</b><small>Get an evidence-based summary, findings, figures, risks, and recommendations.</small></span>
                    </button>
                    <button type="button" className={selectedChatTask === "find" ? "chatTaskCard selected" : "chatTaskCard"} aria-pressed={selectedChatTask === "find"} onClick={() => selectChatTask("find")}>
                      <span className="chatTaskIcon"><Search size={18} /></span>
                      <span><b>Find Specific Information</b><small>Locate facts, dates, figures, technical details, and cited passages.</small></span>
                    </button>
                    <button type="button" className={selectedChatTask === "analyze" ? "chatTaskCard selected" : "chatTaskCard"} aria-pressed={selectedChatTask === "analyze"} onClick={() => selectChatTask("analyze")}>
                      <span className="chatTaskIcon"><Sparkles size={18} /></span>
                      <span><b>Analyze &amp; Explain</b><small>Explain concepts, compare information, and analyze implications with evidence.</small></span>
                    </button>
                  </div>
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
              {(selectedChatTask || messages.length > 0) && <div className="activeTaskRow">
                <label htmlFor="activeChatTask">{selectedChatTask ? "Active task" : "Task"}</label>
                <select id="activeChatTask" value={selectedChatTask} onChange={(event) => selectChatTask(event.target.value)} disabled={busy}>
                  <option value="">General question</option>
                  {Object.entries(CHAT_TASKS).map(([key, task]) => <option key={key} value={key}>{task.label}</option>)}
                </select>
                {selectedChatTask && <button type="button" className="clearActiveTask" onClick={() => selectChatTask("")} disabled={busy}>Clear task</button>}
              </div>}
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
              <details className="scopeControl">
                <summary title={`Current scope: ${selectedSource || "All Documents"}`}>
                  <BookOpen size={15} />
                  <span><small>Search scope</small><b>{selectedSource || "All Documents"}</b></span>
                </summary>
                <div className="scopePopover">
                  <label htmlFor="documentScope">Search within</label>
                  <select id="documentScope" value={selectedSource}
                    onChange={(event) => setSelectedSource(event.target.value)} disabled={busy}>
                    <option value="">All Documents</option>
                    {docs.map((doc, index) => {
                      const name = doc.source || doc.name;
                      return name ? <option key={`${name}-${index}`} value={name}>{name}</option> : null;
                    })}
                  </select>
                  <small>{selectedSource ? "Answers are restricted to this document." : "Search across your entire knowledge base."}</small>
                </div>
              </details>
              <div className="composer">
                <textarea ref={composerRef} rows="1" placeholder="Ask a question about your documents…"
                  value={text} onChange={(event) => setText(event.target.value)}
                  onKeyDown={(event) => {
                    if (event.key === "Enter" && !event.shiftKey) {
                      event.preventDefault(); ask();
                    }
                  }} />
                <button className={`send ${selectedChatTask === "summarize" && !text.trim() ? "sendSummary" : ""}`} disabled={(!text.trim() && selectedChatTask !== "summarize") || busy} onClick={ask} title={selectedChatTask === "summarize" && !text.trim() ? "Summarize selected documents" : "Send question"} aria-label={selectedChatTask === "summarize" && !text.trim() ? "Summarize selected documents" : "Send question"}>
                  {selectedChatTask === "summarize" && !text.trim() ? <>Summarize <Send size={15} /></> : <Send size={17} />}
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

      <nav className="mobileBottomNav" aria-label="Primary navigation">
        <button className={tab === "home" ? "bottomNavItem active" : "bottomNavItem"} onClick={() => selectTab("home")}><Sparkles size={19} /><span>Home</span></button>
        <button className={tab === "docs" ? "bottomNavItem active" : "bottomNavItem"} onClick={openSearch}><Search size={19} /><span>Search</span></button>
        <button className={tab === "upload" ? "bottomNavItem active" : "bottomNavItem"} onClick={() => selectTab("upload")}><FileUp size={19} /><span>Upload</span></button>
        <button className={tab === "favorites" ? "bottomNavItem active" : "bottomNavItem"} onClick={() => selectTab("favorites")}><BookOpen size={19} /><span>Favorites</span></button>
        <button className="bottomNavItem" onClick={() => setMobileNavOpen(true)}><Menu size={19} /><span>More</span></button>
      </nav>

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
            <button className="secondary settingsCategoryButton" type="button" onClick={() => { setSettings(false); setCategoryError(""); setCategoryManagerOpen(true); }}>
              <Settings size={15} /> Manage categories
            </button>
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
