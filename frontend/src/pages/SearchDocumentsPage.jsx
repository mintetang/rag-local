import { Clock3, LoaderCircle, RefreshCw, Search, X } from "lucide-react";
import DocumentList from "../components/documents/DocumentList";

export default function SearchDocumentsPage({ documentSearch, onSearchChange, onConfirmSearch, contentSearchBusy, contentSearchError, documentCategory, onCategoryChange, categories, documentType, onTypeChange, documentSort, onSortChange, docs, visibleDocs, contentResultsBySource, normalizedSearchTerm, onRefresh, onOpenDocument, onRename, onEditText, onDelete, editDisabled, deletingSource, downloadUrl, searchHistory = [], searchHistoryLoading, searchHistoryError, onRefreshSearchHistory, onRestoreSearchHistory, onViewAllSearchHistory }) {
  return <section className="docpage searchWorkspace">
    <div className="workspaceHeader"><div><h1>Search &amp; Documents</h1><p>Find documents by filename or indexed content, then open or manage them.</p></div><span className="documentCountBadge">{docs.length} indexed {docs.length === 1 ? "document" : "documents"}</span></div>
    <label className="unifiedSearch" htmlFor="unifiedDocumentSearch">
      <Search size={18} />
      <input id="unifiedDocumentSearch" type="search" value={documentSearch} onChange={(event) => onSearchChange(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter") { event.preventDefault(); onConfirmSearch(); } }} placeholder="Search filenames and document content" aria-label="Search filenames and document content" />
      <button type="button" className="secondary" onClick={onConfirmSearch} disabled={!documentSearch.trim()}><Search size={15} /> Search</button>
      {contentSearchBusy && <LoaderCircle className="spin" size={16} aria-label="Searching document content" />}
      {documentSearch && <button type="button" onClick={() => onSearchChange("")} aria-label="Clear search" title="Clear search"><X size={16} /></button>}
    </label>
    <small className="searchTips">Search normally for general questions or keywords. Use quotation marks (“...” or ‘...’) to find an exact phrase, for example “Mendix” or “SAP Quality Management”.</small>
    {contentSearchError && <small role="alert" className="errorText workspaceError">{contentSearchError}</small>}
    <div className="quickFilters" aria-label="Filter by category">
      <button type="button" className={documentCategory === "all" ? "quickFilter active" : "quickFilter"} onClick={() => onCategoryChange("all")}>All categories</button>
      {categories.map((category) => <button type="button" key={category.id} className={String(documentCategory) === String(category.id) ? "quickFilter active" : "quickFilter"} onClick={() => onCategoryChange(String(category.id))}>{category.name}</button>)}
    </div>
    <details className="advancedFilters"><summary>Advanced filters and sorting</summary>
      <div className="advancedFilterControls">
        <label className="documentFilterSelect"><span>File type</span><select value={documentType} onChange={(event) => onTypeChange(event.target.value)} aria-label="Filter documents by file type"><option value="all">All types</option><option value="pdf">PDF</option><option value="docx">DOCX</option><option value="txt">TXT</option><option value="md">Markdown</option></select></label>
        <label className="documentFilterSelect"><span>Sort by</span><select value={documentSort} onChange={(event) => onSortChange(event.target.value)} aria-label="Sort documents"><option value="relevance">Relevance</option><option value="name">Filename A–Z</option><option value="updated">Recently updated</option><option value="created">Recently added</option></select></label>
        {(documentType !== "all" || documentSort !== "created") && <button className="clearDocumentFilters" type="button" onClick={() => { onTypeChange("all"); onSortChange("created"); }}>Reset advanced filters</button>}
      </div>
    </details>
    <aside className="recentSearches" aria-label="Recent searches">
      <div className="recentSearchesHeader"><h2><Clock3 size={15} /> Recent searches</h2><button type="button" className="recentSearchesViewAll" onClick={onViewAllSearchHistory}>View all</button></div>
      {searchHistoryLoading && !searchHistory.length ? <p className="recentSearchesState"><LoaderCircle className="spin" size={14} /> Loading recent searches...</p>
        : searchHistoryError ? <div className="recentSearchesState recentSearchesError" role="alert"><span>Recent searches unavailable.</span><button type="button" onClick={onRefreshSearchHistory}>Retry</button></div>
          : searchHistory.length ? <div className="recentSearchesItems">{searchHistory.slice(0, 10).map((entry) => <button type="button" className="recentSearchItem" key={entry.id} title={entry.query} onClick={() => onRestoreSearchHistory(entry)}><Search size={13} /><span>{entry.query}</span></button>)}</div>
            : <p className="recentSearchesState">No recent searches yet.</p>}
    </aside>
    <div className="documentListHeader workspaceListHeader"><div><h2>Documents</h2><small>{visibleDocs.length} of {docs.length} indexed {docs.length === 1 ? "document" : "documents"}</small></div><button className="iconButton" onClick={onRefresh} title="Refresh documents" aria-label="Refresh documents"><RefreshCw size={16} /></button></div>
    <DocumentList docs={docs} visibleDocs={visibleDocs} contentSearchBusy={contentSearchBusy} searchTerm={documentSearch} contentResultsBySource={contentResultsBySource} normalizedSearchTerm={normalizedSearchTerm} onOpenDocument={onOpenDocument} onRename={onRename} onEditText={onEditText} onDelete={onDelete} editDisabled={editDisabled} deletingSource={deletingSource} downloadUrl={downloadUrl} />
  </section>;
}
