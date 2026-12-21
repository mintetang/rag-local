import { BookOpen, Download, FileText, MoreVertical, Pencil, Star, Trash2 } from "lucide-react";

export default function DocumentRow({ doc, searchTerm, match, filenameMatched, onOpenDocument, onRename, onEditText, onDelete, editDisabled, deletingSource, downloadUrl }) {
  const name = doc.source || doc.name || "Untitled document";
  const extension = name.includes(".") ? name.split(".").pop().toUpperCase() : "FILE";
  return <article className="compactDocumentRow" key={name}>
    <button className="compactDocumentOpen" type="button" onClick={() => onOpenDocument(name)} title={`View details for ${name}`}>
      <span className="compactFileIcon"><FileText size={17} /></span>
      <span className="compactDocumentInfo"><b title={name}>{name}</b><small>{extension} <span>·</span> {doc.category_name || "General"}</small></span>
    </button>
    {searchTerm && <span className="matchBadges">{filenameMatched && match ? <span className="matchBadge both">Filename + content</span> : filenameMatched ? <span className="matchBadge">Filename</span> : match ? <span className="matchBadge content">Content</span> : null}</span>}
    <details className="docActionMenu">
      <summary aria-label={`Actions for ${name}`} title="Document actions"><MoreVertical size={17} /></summary>
      <div className="docActionMenuItems">
        <button type="button" onClick={() => onRename(name)}><Pencil size={14} /> Rename</button>
        {name.toLowerCase().endsWith(".txt") && <button type="button" onClick={() => onEditText(name)} disabled={editDisabled}><Pencil size={14} /> Edit text</button>}
        <button type="button" onClick={() => onOpenDocument(name)}><BookOpen size={14} /> Details</button>
        <button type="button" onClick={doc.onToggleFavorite} disabled={doc.favoriteBusy || doc.favoriteLoading} aria-pressed={Boolean(doc.favoriteId)}>
          <Star size={14} fill={doc.favoriteId ? "currentColor" : "none"} /> {doc.favoriteId ? "Remove favorite" : "Add to favorites"}
        </button>
        {/\.(pdf|docx|txt|md)$/i.test(name) && <a href={downloadUrl(name)} download={name}><Download size={14} /> Download</a>}
        <button type="button" className="menuDelete" onClick={() => onDelete(name)} disabled={Boolean(deletingSource)}><Trash2 size={14} /> {deletingSource === name ? "Deleting…" : "Delete"}</button>
      </div>
    </details>
    {doc.favoriteError && <p className="favoriteActionError" role="alert">{doc.favoriteError}</p>}
    {match && <div className="contentMatchDetails"><small>{match.occurrence_count} occurrence(s) in {match.matching_chunks} matching chunk(s){match.pages?.length ? ` · Pages ${match.pages.join(", ")}` : ""}</small>
      {(match.snippets || []).slice(0, 3).map((snippet, index) => <p key={`${name}-snippet-${index}`}>{snippet.page != null ? <b>Page {snippet.page}: </b> : null}{snippet.text}</p>)}
    </div>}
  </article>;
}
