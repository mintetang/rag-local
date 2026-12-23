import React, { useEffect, useRef, useState } from "react";
import {
  Sparkles, Send, FileUp, FileText, Download, Trash2, RefreshCw,
  Settings, MessageSquare, Plus, Activity, BookOpen, LoaderCircle, X,
  Pencil, Menu, MoreVertical, CheckCircle2, AlertCircle, File, Search,
} from "lucide-react";
import { api } from "./api";
import AppShell from "./app/AppShell";
import AppHeader from "./components/layout/AppHeader";
import MobileBottomNav from "./components/layout/MobileBottomNav";
import Sidebar from "./components/layout/Sidebar";
import HomePage from "./pages/HomePage";
import FavoritesPage from "./pages/FavoritesPage";
import SearchHistoryPage from "./pages/SearchHistoryPage";
import CreateTextDocumentPage from "./pages/CreateTextDocumentPage";
import UploadDocumentsPage from "./pages/UploadDocumentsPage";
import SearchDocumentsPage from "./pages/SearchDocumentsPage";
import DocumentDetailsModal from "./components/documents/DocumentDetailsModal";
import CategoryManagerModal from "./components/documents/CategoryManagerModal";
import ChatWelcome from "./components/chat/ChatWelcome";
import ChatMessageList from "./components/chat/ChatMessageList";
import ChatComposer from "./components/chat/ChatComposer";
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
  const [favorites, setFavorites] = useState([]);
  const [favoritesLoading, setFavoritesLoading] = useState(false);
  const [favoritesBusy, setFavoritesBusy] = useState(false);
  const [favoritesError, setFavoritesError] = useState("");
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
  const [documentSort, setDocumentSort] = useState("created");
  const [searchHistory, setSearchHistory] = useState([]);
  const [searchHistoryLoading, setSearchHistoryLoading] = useState(false);
  const [searchHistoryError, setSearchHistoryError] = useState("");
  const [searchHistoryBusyId, setSearchHistoryBusyId] = useState(null);
  const [searchHistoryClearing, setSearchHistoryClearing] = useState(false);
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
  const searchHistoryRequestRef = useRef(0);
  const restoredSearchSignatureRef = useRef(null);
  const confirmedSearchSignatureRef = useRef(null);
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

  const visibleDocsWithFavorites = visibleDocs.map((doc) => {
    const source = String(doc.source || doc.name || "Untitled document");
    const favorite = favorites.find((item) => item.target_type === "document" && item.document_source === source);
    return {
      ...doc,
      favoriteId: favorite?.id,
      favoriteBusy: favoritesBusy,
      favoriteLoading: favoritesLoading,
      favoriteError: favoritesError,
      onToggleFavorite: () => toggleDocumentFavorite(source),
    };
  });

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

  async function refreshFavorites() {
    setFavoritesLoading(true);
    setFavoritesError("");
    try {
      const data = await api.favorites();
      setFavorites(Array.isArray(data) ? data : []);
    } catch (err) {
      setFavoritesError(`Could not load favorites: ${err.message}`);
    } finally {
      setFavoritesLoading(false);
    }
  }

  async function saveFavorite(payload) {
    setFavoritesBusy(true);
    setFavoritesError("");
    try {
      const favorite = await api.createFavorite(payload);
      setFavorites((current) => {
        const sameTarget = (item) => favorite.target_type === "document"
          ? item.target_type === "document" && item.document_source === favorite.document_source
          : item.target_type === "conversation" && item.conversation_id === favorite.conversation_id;
        const existingIndex = current.findIndex((item) => item.id === favorite.id || sameTarget(item));
        if (existingIndex < 0) return [favorite, ...current];
        return current.map((item, index) => index === existingIndex ? favorite : item);
      });
      return favorite;
    } catch (err) {
      setFavoritesError(`Could not save favorite: ${err.message}`);
      return null;
    } finally {
      setFavoritesBusy(false);
    }
  }

  function addDocumentFavorite(source) {
    if (!source) return Promise.resolve(null);
    return saveFavorite({ document_source: source });
  }

  function addConversationFavorite(conversationId) {
    if (!conversationId) return Promise.resolve(null);
    return saveFavorite({ conversation_id: conversationId });
  }

  async function removeFavorite(favoriteId) {
    if (!favoriteId) return;
    setFavoritesBusy(true);
    setFavoritesError("");
    try {
      await api.deleteFavorite(favoriteId);
      setFavorites((current) => current.filter((favorite) => favorite.id !== favoriteId));
    } catch (err) {
      setFavoritesError(`Could not remove favorite: ${err.message}`);
    } finally {
      setFavoritesBusy(false);
    }
  }

  function toggleDocumentFavorite(source) {
    const existing = favorites.find((favorite) => favorite.target_type === "document" && favorite.document_source === source);
    return existing ? removeFavorite(existing.id) : addDocumentFavorite(source);
  }

  async function refreshSearchHistory() {
    const requestId = ++searchHistoryRequestRef.current;
    setSearchHistoryLoading(true);
    setSearchHistoryError("");
    try {
      const data = await api.searchHistory();
      if (requestId === searchHistoryRequestRef.current) {
        setSearchHistory(Array.isArray(data) ? data : []);
      }
    } catch (err) {
      if (requestId === searchHistoryRequestRef.current) {
        setSearchHistoryError(`Could not load search history: ${err.message}`);
      }
    } finally {
      if (requestId === searchHistoryRequestRef.current) setSearchHistoryLoading(false);
    }
  }

  async function recordSearchHistory(query, filters = {}) {
    const normalizedQuery = String(query ?? "").trim();
    if (!normalizedQuery) return null;
    searchHistoryRequestRef.current += 1;
    setSearchHistoryError("");
    try {
      const entry = await api.createSearchHistory({
        query: normalizedQuery,
        category_filter: filters.categoryFilter ?? documentCategory,
        file_type_filter: filters.fileTypeFilter ?? documentType,
        sort_option: filters.sortOption ?? documentSort,
      });
      setSearchHistory((current) => [entry, ...current.filter((item) => item.id !== entry.id)].slice(0, 30));
      return entry;
    } catch (err) {
      setSearchHistoryError(`Could not record search: ${err.message}`);
      return null;
    }
  }

  async function deleteSearchHistoryEntry(historyId) {
    if (historyId == null || searchHistoryBusyId != null || searchHistoryClearing) return;
    setSearchHistoryBusyId(historyId);
    searchHistoryRequestRef.current += 1;
    setSearchHistoryError("");
    try {
      await api.deleteSearchHistory(historyId);
      setSearchHistory((current) => current.filter((entry) => entry.id !== historyId));
    } catch (err) {
      setSearchHistoryError(`Could not delete search history entry: ${err.message}`);
    } finally { setSearchHistoryBusyId(null); }
  }

  async function clearSearchHistory() {
    if (searchHistoryClearing || searchHistoryBusyId != null) return;
    setSearchHistoryClearing(true);
    searchHistoryRequestRef.current += 1;
    setSearchHistoryError("");
    try {
      await api.clearSearchHistory();
      setSearchHistory([]);
    } catch (err) {
      setSearchHistoryError(`Could not clear search history: ${err.message}`);
    } finally { setSearchHistoryClearing(false); }
  }

  function restoreSearchHistoryEntry(entry) {
    if (!entry) return;
    const query = String(entry.query ?? "");
    const categoryFilter = entry.category_filter || "all";
    const fileTypeFilter = entry.file_type_filter || "all";
    const sortOption = entry.sort_option || "created";
    const searchInputsChange = query !== documentSearch || categoryFilter !== documentCategory || fileTypeFilter !== documentType;
    restoredSearchSignatureRef.current = searchInputsChange
      ? JSON.stringify([query.trim(), categoryFilter, fileTypeFilter, sortOption])
      : null;
    invalidateContentSearch();
    setDocumentSearch(query);
    setDocumentCategory(categoryFilter);
    setDocumentType(fileTypeFilter);
    setDocumentSort(sortOption);
    setTab("docs");
    setMobileNavOpen(false);
  }

  useEffect(() => { refresh(); }, []);

  useEffect(() => {
    refreshFavorites();
    refreshSearchHistory();
  }, []);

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
          const historySignature = JSON.stringify([query, documentCategory, documentType, documentSort]);
          if (restoredSearchSignatureRef.current === historySignature) {
            restoredSearchSignatureRef.current = null;
          }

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

  function startNewChat(source = "") {
    if (busy || historyLoading) return;
    setCurrentConversationId(null);
    setSelectedSource(source);
    setRecentlyUploadedSources([]);
    setMessages([]);
    setSelectedChatTask("");
    setText("");
    setTab("chat");
    setMobileNavOpen(false);
    setError("");
  }

  async function askQuestionAboutDocument(source) {
    if (!source || busy || historyLoading) return;
    closeDocumentDetails();
    startNewChat(source);
    setHistoryLoading(true);
    try {
      const conversation = await api.createConversation();
      if (!conversation?.id) throw new Error("The new conversation did not return an ID.");
      setCurrentConversationId(conversation.id);
      await refreshConversations();
    } catch (err) {
      setError(`Could not create a new document conversation: ${err.message}`);
    } finally {
      setHistoryLoading(false);
    }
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
      await refreshFavorites();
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
      return false;
    }
    if (uploading) {
      if (dedicated) setCreatedDocumentError("Another upload is already in progress. Please wait for it to finish.");
      else setError("Another upload is already in progress. Please wait for it to finish.");
      return false;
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
      return true;
    } catch (err) {
      const message = err?.message || "Text upload failed for an unknown reason.";
      setUploadItems((current) => current.map((entry) => entry.id === itemId
        ? { ...entry, status: "error", message }
        : entry));
      if (dedicated) {
        setCreatedDocumentError(`Could not save and index the text document: ${message}`);
        setCreatedDocumentProgress("");
      } else setError(`Text upload failed: ${message}`);
      return false;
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
      const saved = await uploadPastedText({ dedicated: true, content, filename, categoryId: createdDocumentCategory });
      if (saved) {
        setCreatedDocumentTitle("");
        setCreatedDocumentText("");
        setCreatedDocumentCategory(String(categories.find((category) => category.name === "General")?.id ?? categories[0]?.id ?? ""));
      }
    } finally {
      createdTextSaveRef.current = false;
      setCreatedDocumentSaving(false);
    }
  }

  async function ask(quickActionPrompt = null) {
    const isQuickAction = typeof quickActionPrompt === "string";
    const typedQuestion = isQuickAction ? quickActionPrompt : text.trim();
    if (busy || historyLoading) return;
    if (!isQuickAction && !typedQuestion && selectedChatTask !== "summarize") {
      setError(selectedChatTask === "find"
        ? "Enter the information you want to find."
        : selectedChatTask === "analyze"
          ? "Enter what you want analyzed or explained."
          : "Enter a question about your documents.");
      return;
    }
    const visibleQuestion = typedQuestion || (selectedSource ? `Summarize ${selectedSource}.` : "Summarize the selected documents.");
    const task = isQuickAction ? null : CHAT_TASKS[selectedChatTask];
    const question = task
      ? `${visibleQuestion}\n\n[Chat task intent: ${task.intent}]`
      : visibleQuestion;
    if (!isQuickAction) setText("");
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
      await refreshFavorites();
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
      await refreshFavorites();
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
    restoredSearchSignatureRef.current = null;
    confirmedSearchSignatureRef.current = null;
    invalidateContentSearch();
    setContentSearchBusy(Boolean(value.trim()));
    setDocumentSearch(value);
  }
  function confirmDocumentSearch() {
    const query = documentSearch.trim();
    if (!query) return;
    const signature = JSON.stringify([query, documentCategory, documentType, documentSort]);
    if (confirmedSearchSignatureRef.current === signature) return;
    confirmedSearchSignatureRef.current = signature;
    void recordSearchHistory(query, {
      categoryFilter: documentCategory,
      fileTypeFilter: documentType,
      sortOption: documentSort,
    });
  }
  function updateDocumentCategory(value) {
    restoredSearchSignatureRef.current = null;
    invalidateContentSearch();
    setDocumentCategory(value);
  }
  function updateDocumentType(value) {
    restoredSearchSignatureRef.current = null;
    invalidateContentSearch();
    setDocumentType(value);
  }
  function selectChatTask(taskKey) {
    setSelectedChatTask(taskKey);
    setText("");
    setError("");
  }
  const pageTitle = ({ home: "Home", chat: "General AI Chat", upload: "Upload Documents", createText: "Create Text Documents", docs: "Search Documents", favorites: "Favorites", searchHistory: "Search History" })[tab] || "Home";

  return (
    <AppShell
      sidebar={<Sidebar
        mobileNavOpen={mobileNavOpen}
        onCloseMobileNav={() => setMobileNavOpen(false)}
        tab={tab}
        startNewChat={() => startNewChat()}
        selectTab={selectTab}
        openSearch={openSearch}
        refreshSearchHistory={refreshSearchHistory}
        refreshConversations={refreshConversations}
        conversations={conversations}
        currentConversationId={currentConversationId}
        historyLoading={historyLoading}
        busy={busy}
        openConversation={openConversation}
        renameConversation={renameConversation}
        removeConversation={removeConversation}
        favorites={favorites}
        favoritesBusy={favoritesBusy}
        favoritesLoading={favoritesLoading}
        favoritesError={favoritesError}
        onAddConversationFavorite={addConversationFavorite}
        onRemoveFavorite={removeFavorite}
        refresh={refresh}
        docs={docs}
        openDocumentDetails={openDocumentDetails}
        health={health}
        onOpenSettings={() => setSettings(true)}
      />}
      header={<AppHeader
        pageTitle={pageTitle}
        health={health}
        onOpenNavigation={() => setMobileNavOpen(true)}
        onOpenSettings={() => setSettings(true)}
      />}
      mobileBottomNav={<MobileBottomNav
        tab={tab}
        selectTab={selectTab}
        openSearch={openSearch}
        refreshSearchHistory={refreshSearchHistory}
        onOpenMore={() => setMobileNavOpen(true)}
      />}
      overlays={(
        <>
          <input hidden type="file" multiple
            accept=".pdf,application/pdf,.docx,application/vnd.openxmlformats-officedocument.wordprocessingml.document,.txt,text/plain,.md,text/markdown"
            ref={fileRef}
            onChange={(event) => { uploadFiles(event.target.files); event.target.value = ""; }} />

          {error && <div className="errorToast"><span>{error}</span><button onClick={() => setError("")}><X size={15} /></button></div>}

          <DocumentDetailsModal
            selectedDocument={selectedDocument}
            onClose={closeDocumentDetails}
            documentContent={documentContent}
            docs={docs}
            documentEditLoading={documentEditLoading}
            documentEditSaving={documentEditSaving}
            onRename={renameDocument}
            onStartEditingText={startEditingDocumentText}
            busy={busy}
            historyLoading={historyLoading}
            onAskQuestion={askQuestionAboutDocument}
            deletingSource={deletingSource}
            onDelete={requestDocumentDelete}
            documentEditError={documentEditError}
            documentEditMode={documentEditMode}
            onCancelEditingText={cancelEditingDocumentText}
            onSaveText={saveDocumentText}
            documentEditText={documentEditText}
            onDocumentEditTextChange={setDocumentEditText}
            documentContentLoading={documentContentLoading}
            documentContentError={documentContentError}
            getChunkText={getChunkText}
            onRefreshPreview={openDocumentDetails}
            downloadUrl={api.documentDownloadUrl}
            viewUrl={api.documentViewUrl}
            favoriteId={favorites.find((favorite) => favorite.target_type === "document" && favorite.document_source === selectedDocument)?.id}
            favoritesBusy={favoritesBusy}
            favoritesLoading={favoritesLoading}
            favoritesError={favoritesError}
            onToggleFavorite={toggleDocumentFavorite}
          />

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
                    {deletingSource ? <><LoaderCircle className="spin" size={15} /> Deleting…</> : <><Trash2 size={15} /> Confirm Delete</>}
                  </button>
                </div>
              </div>
            </div>
          )}

          <CategoryManagerModal
            open={categoryManagerOpen}
            onClose={() => setCategoryManagerOpen(false)}
            categoryBusy={categoryBusy}
            editingCategoryId={editingCategoryId}
            categoryName={categoryName}
            onCategoryNameChange={setCategoryName}
            categoryDescription={categoryDescription}
            onCategoryDescriptionChange={setCategoryDescription}
            onCancelEdit={() => { setEditingCategoryId(null); setCategoryName(""); setCategoryDescription(""); }}
            onSave={saveCategory}
            categoryError={categoryError}
            categories={categories}
            onBeginEdit={beginEditCategory}
            onRemove={removeCategory}
          />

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
        </>
      )}
    >
        {tab === "home" ? (
          <HomePage openSearch={openSearch} selectTab={selectTab} health={health} documentCount={docs.length} />
        ) : tab === "createText" ? (
          <CreateTextDocumentPage
            createdDocumentTitle={createdDocumentTitle}
            onTitleChange={(event) => { setCreatedDocumentTitle(event.target.value); setCreatedDocumentError(""); setCreatedDocumentSuccess(null); }}
            createdDocumentText={createdDocumentText}
            onTextChange={(event) => { setCreatedDocumentText(event.target.value); setCreatedDocumentError(""); setCreatedDocumentSuccess(null); }}
            createdDocumentCategory={createdDocumentCategory}
            onCategoryChange={(event) => setCreatedDocumentCategory(event.target.value)}
            categoriesLoading={categoriesLoading}
            categoryLoadError={categoryLoadError}
            categories={categories}
            onRetryCategories={refresh}
            createdDocumentError={createdDocumentError}
            createdDocumentSaving={createdDocumentSaving}
            createdDocumentProgress={createdDocumentProgress}
            createdDocumentSuccess={createdDocumentSuccess}
            onOpenDocument={openDocumentDetails}
            onClear={() => { setCreatedDocumentTitle(""); setCreatedDocumentText(""); setCreatedDocumentError(""); setCreatedDocumentSuccess(null); setCreatedDocumentProgress(""); }}
            onSave={saveCreatedTextDocument}
            uploading={uploading}
            onBackHome={() => selectTab("home")}
          />
        ) : tab === "favorites" ? (
          <FavoritesPage
            favorites={favorites}
            favoritesLoading={favoritesLoading}
            favoritesBusy={favoritesBusy}
            favoritesError={favoritesError}
            onRefresh={refreshFavorites}
            onRemoveFavorite={removeFavorite}
            onOpenDocument={openDocumentDetails}
            onOpenConversation={openConversation}
            selectTab={selectTab}
          />
        ) : tab === "searchHistory" ? (
          <SearchHistoryPage entries={searchHistory} loading={searchHistoryLoading} busyId={searchHistoryBusyId} clearing={searchHistoryClearing}
            error={searchHistoryError} onRefresh={refreshSearchHistory} onRestore={(entry) => entry ? restoreSearchHistoryEntry(entry) : openSearch()}
            onDelete={deleteSearchHistoryEntry} onClear={clearSearchHistory} />
        ) : tab === "upload" ? (
          <UploadDocumentsPage
            categories={categories}
            selectedUploadCategory={selectedUploadCategory}
            onCategoryChange={setSelectedUploadCategory}
            uploading={uploading}
            dragActive={dragActive}
            onChooseFile={chooseFile}
            onDragEnter={(event) => { event.preventDefault(); if (!uploading) { dropDepth.current += 1; setDragActive(true); } }}
            onDragOver={(event) => { event.preventDefault(); if (event.dataTransfer) event.dataTransfer.dropEffect = "copy"; }}
            onDragLeave={(event) => { event.preventDefault(); dropDepth.current = Math.max(0, dropDepth.current - 1); if (!dropDepth.current) setDragActive(false); }}
            onDrop={(event) => { event.preventDefault(); dropDepth.current = 0; setDragActive(false); uploadFiles(event.dataTransfer.files); }}
            uploadItems={uploadItems}
            onClearActivity={() => setUploadItems([])}
            onOpenDocument={openDocumentDetails}
          />
        ) : tab === "docs" ? (
          <SearchDocumentsPage
            documentSearch={documentSearch}
            onSearchChange={updateDocumentSearch}
            onConfirmSearch={confirmDocumentSearch}
            contentSearchBusy={contentSearchBusy}
            contentSearchError={contentSearchError}
            documentCategory={documentCategory}
            onCategoryChange={updateDocumentCategory}
            categories={categories}
            documentType={documentType}
            onTypeChange={updateDocumentType}
            documentSort={documentSort}
            onSortChange={setDocumentSort}
            docs={docs}
            visibleDocs={visibleDocsWithFavorites}
            contentResultsBySource={contentResultsBySource}
            normalizedSearchTerm={normalizedSearchTerm}
            onRefresh={refresh}
            onOpenDocument={openDocumentDetails}
            onRename={renameDocument}
            onEditText={startEditingDocumentText}
            onDelete={requestDocumentDelete}
            editDisabled={documentEditLoading || documentEditSaving}
            deletingSource={deletingSource}
            downloadUrl={api.documentDownloadUrl}
            searchHistory={searchHistory}
            searchHistoryLoading={searchHistoryLoading}
            searchHistoryError={searchHistoryError}
            onRefreshSearchHistory={refreshSearchHistory}
            onRestoreSearchHistory={restoreSearchHistoryEntry}
            onViewAllSearchHistory={() => { selectTab("searchHistory"); refreshSearchHistory(); }}
          />
        ) : (
          <section className="chat">
            <div className="chatToolbar">
              <span>{currentConversationId ? (conversations.find((conversation) => conversation.id === currentConversationId)?.title || "Conversation") : "New conversation"}</span>
              <div>
                <button type="button" className="secondary" onClick={() => startNewChat()} disabled={busy}><Plus size={15} /> New Chat</button>
                <button type="button" className="secondary chatHistoryShortcut" onClick={() => setMobileNavOpen(true)}><MessageSquare size={15} /> History</button>
              </div>
            </div>
            <div className="scroll" ref={scrollRef}>
              {!messages.length ? <ChatWelcome selectedChatTask={selectedChatTask} onSelectTask={selectChatTask} /> : <ChatMessageList messages={messages} busy={busy} historyLoading={historyLoading} onQuickAction={(action) => ask(action === "simplify"
                ? "Please explain the previous answer in plain language. Use shorter sentences and familiar examples. Preserve the original meaning and important facts. Avoid unnecessary technical terminology."
                : action === "businessExamples"
                  ? "Based on the previous explanation, provide practical business examples relevant to warehouse operations and management. Include warehouse KPIs, automation, bottlenecks, material flow and management decisions where relevant. Clearly distinguish examples and recommendations from facts stated in the source document."
                : action === "presentationBrief"
                  ? "請根據目前對話中正在討論的主要文件，整理成一份精簡、完整的繁體中文管理簡報。\n\n來源優先順序：\n1. 目前對話中引用或選取的文件是主要事實來源。\n2. 目前對話脈絡可作為補充背景、簡報架構及管理需求。\n3. 先前的 assistant 回答只能作為補充參考，不可作為唯一來源。\n4. 如果無法識別主要文件，請先詢問使用者要使用哪份文件，不要自行選擇無關文件。\n\n簡報要求：\n1. 使用自然、專業且容易理解的繁體中文。\n2. 根據文件內容與複雜度決定合理的投影片數量，並以合乎邏輯的順序組織內容。\n3. 每張投影片都必須包含標題、3–5 個重點、建議的視覺呈現方式及講者備註。\n4. 保留文件的主要架構、核心訊息、重要結論、事實、數據、技術條件及限制。\n5. 避免不必要的重複及過多細節。\n6. 清楚區分來源文件中的事實、分析、管理建議及說明性例子。\n7. 不可虛構或加入來源不支持的資訊。\n8. 保留實際來源引用及 PDF 頁碼；不可猜測頁碼。\n9. 明確指出證據或來源內容的限制。\n10. 優先使用目前對話中的文件及既有內容，避免不必要的無關檢索。\n\n請直接輸出完整的繁體中文簡報內容，不要只提供一般摘要。"
                  : "請用繁體中文簡要說明上一則回答。\n\n請使用自然、清楚、容易理解的中文，盡量以簡短句子和重點條列呈現。保留原回答的重要事實、數據、技術意義及必要條件，不要自行添加未經來源支持的資訊。避免不必要的專業術語；如必須使用，請簡單解釋。若原回答包含文件引用，請保留相關來源引用。")} renderMessageMarkdown={renderMessageMarkdown} groupMessageSources={groupMessageSources} documentViewUrl={api.documentViewUrl} documentDownloadUrl={api.documentDownloadUrl} />}
            </div>
            <ChatComposer
              selectedChatTask={selectedChatTask}
              taskOptions={CHAT_TASKS}
              onSelectTask={selectChatTask}
              messages={messages}
              busy={busy}
              recentlyUploadedSources={recentlyUploadedSources}
              onDismissSuggestions={() => setRecentlyUploadedSources([])}
              onOpenDocument={openDocumentDetails}
              onUseDocumentSuggestion={useDocumentSuggestion}
              docs={docs}
              selectedSource={selectedSource}
              onSelectSource={setSelectedSource}
              historyLoading={historyLoading}
              composerRef={composerRef}
              text={text}
              onTextChange={setText}
              onAsk={ask}
              onOpenSettings={() => setSettings(true)}
            />
          </section>
        )}
      </AppShell>
  );
}
