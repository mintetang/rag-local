import { Clock3, LoaderCircle, RefreshCw, Search, Trash2 } from "lucide-react";

function formatTimestamp(value) {
  if (!value) return "Timestamp unavailable";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "Timestamp unavailable" : date.toLocaleString();
}

export default function SearchHistoryPage({ entries = [], loading, busyId, clearing, error, onRefresh, onRestore, onDelete, onClear }) {
  return <section className="docpage searchHistoryPage">
    <div className="heading">
      <div><h1>Search History</h1><p>Your latest searches and their filters.</p></div>
      <div className="searchHistoryActions">
        <button className="secondary" type="button" onClick={onRefresh} disabled={loading || clearing || busyId != null}>
          {loading ? <LoaderCircle className="spin" size={15} /> : <RefreshCw size={15} />} Refresh
        </button>
        <button className="secondary" type="button" onClick={onClear} disabled={!entries.length || loading || clearing || busyId != null}>
          {clearing ? <LoaderCircle className="spin" size={15} /> : <Trash2 size={15} />} Clear all
        </button>
      </div>
    </div>
    {error && <div className="favoriteError" role="alert"><span>{error}</span><button className="secondary" type="button" onClick={onRefresh}>Try again</button></div>}
    {loading && !entries.length ? <div className="favoriteState"><LoaderCircle className="spin" size={20} /> Loading search history...</div>
      : entries.length ? <div className="searchHistoryList">{entries.slice(0, 30).map((entry) => <article className="searchHistoryItem" key={entry.id}>
        <button type="button" className="searchHistoryOpen" onClick={() => onRestore(entry)} disabled={busyId != null || clearing}>
          <span className="favoriteIcon"><Search size={17} /></span><span className="favoriteInfo"><b title={entry.query}>{entry.query || "Empty search"}</b>
            <small>Category: {entry.category_filter || "all"} · File type: {entry.file_type_filter || "all"} · Sort: {entry.sort_option || "relevance"}</small>
            <small className="searchHistoryTimestamp"><Clock3 size={12} /> {formatTimestamp(entry.created_at || entry.timestamp)}</small>
          </span>
        </button>
        <button className="favoriteRemove" type="button" title="Delete search" aria-label={`Delete search: ${entry.query || "search"}`} disabled={busyId != null || clearing}
          onClick={() => onDelete(entry.id)}>{busyId === entry.id ? <LoaderCircle className="spin" size={15} /> : <Trash2 size={15} />}</button>
      </article>)}</div> : <div className="emptyState"><Clock3 size={24} /><b>No search history yet</b><p>Searches will appear here when you use Search Documents.</p>
        <button className="secondary" type="button" onClick={() => onRestore(null)}>Go to Search Documents</button></div>}
  </section>;
}
