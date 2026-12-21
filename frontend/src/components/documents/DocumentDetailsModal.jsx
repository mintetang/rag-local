import { BookOpen, Download, LoaderCircle, MessageSquare, Pencil, RefreshCw, Star, Trash2, X } from "lucide-react";

export default function DocumentDetailsModal({ selectedDocument, onClose, documentContent, docs, documentEditLoading, documentEditSaving, onRename, onStartEditingText, busy, historyLoading, onAskQuestion, deletingSource, onDelete, documentEditError, documentEditMode, onCancelEditingText, onSaveText, documentEditText, onDocumentEditTextChange, documentContentLoading, documentContentError, getChunkText, onRefreshPreview, downloadUrl, viewUrl, favoriteId, favoritesBusy, favoritesLoading, favoritesError, onToggleFavorite }) {
  if (!selectedDocument) return null;
  return <div className="overlay documentDetailOverlay" onClick={onClose}>
    <div className="modal documentDetailModal" role="dialog" aria-modal="true" aria-labelledby="documentDetailTitle" onClick={(event) => event.stopPropagation()}>
      <div className="modalhead">
        <div><h2 id="documentDetailTitle">Document details</h2><p>{selectedDocument}</p></div>
        <button onClick={onClose} aria-label="Close document details"><X /></button>
      </div>
      <div className="documentDetailMeta">
        <div><small>File type</small><b>{selectedDocument.includes(".") ? selectedDocument.split(".").pop().toUpperCase() : "Unknown"}</b></div>
        <div><small>Indexed chunks</small><b>{documentContent?.chunk_count ?? docs.find((doc) => (doc.source || doc.name) === selectedDocument)?.chunks ?? "–"}</b></div>
      </div>
      <div className="documentDetailActions">
        <button className="secondary" type="button" onClick={() => onToggleFavorite(selectedDocument)} disabled={favoritesBusy || favoritesLoading} aria-pressed={Boolean(favoriteId)}>
          <Star size={15} fill={favoriteId ? "currentColor" : "none"} /> {favoriteId ? "Remove favorite" : "Add to favorites"}
        </button>
        <button className="secondary" type="button" onClick={() => onRename(selectedDocument)}><Pencil size={15} /> Rename</button>
        {selectedDocument.toLowerCase().endsWith(".txt") && <button className="secondary" type="button" onClick={() => onStartEditingText(selectedDocument)} disabled={documentEditLoading || documentEditSaving}>{documentEditLoading ? <LoaderCircle className="spin" size={15} /> : <Pencil size={15} />} Edit TXT</button>}
        {/\.(pdf|docx|txt|md)$/i.test(selectedDocument) && <a className="download" href={downloadUrl(selectedDocument)} download={selectedDocument}><Download size={15} /> Download original</a>}
        {selectedDocument.toLowerCase().endsWith(".pdf") && <a className="download" href={viewUrl(selectedDocument, 1)} target="_blank" rel="noopener noreferrer"><BookOpen size={15} /> View PDF</a>}
        <button className="secondary" type="button" onClick={() => onAskQuestion(selectedDocument)} disabled={busy || historyLoading}><MessageSquare size={15} /> Ask Question</button>
        <button className="delete" type="button" onClick={() => onDelete(selectedDocument)} disabled={Boolean(deletingSource)}><Trash2 size={15} /> Delete</button>
      </div>
      {favoritesError && <p className="favoriteActionError" role="alert">{favoritesError}</p>}
      {documentEditError && <p className="documentPreviewError">{documentEditError}</p>}
      {documentEditMode ? <section className="documentPreview" aria-label="Edit TXT document content">
        <div className="documentPreviewHeader"><div><b>Edit TXT content</b><small>Save to update and re-index this TXT document.</small></div></div>
        <div style={{ display: "flex", justifyContent: "flex-end", gap: 8, margin: "8px 0" }}>
          <button className="secondary" type="button" onClick={onCancelEditingText} disabled={documentEditSaving}>Cancel</button>
          <button className="primary" type="button" onClick={onSaveText} disabled={documentEditSaving || !documentEditText.trim()}>{documentEditSaving ? <><LoaderCircle className="spin" size={15} /> Saving and indexing…</> : "Save changes"}</button>
        </div>
        <textarea value={documentEditText} onChange={(event) => onDocumentEditTextChange(event.target.value)} disabled={documentEditSaving} aria-label="TXT document content" style={{ width: "100%", height: "min(38vh, 280px)", minHeight: 160, maxHeight: "45vh", resize: "vertical", boxSizing: "border-box", padding: 12, border: "1px solid var(--border, #d9dee7)", borderRadius: 8, background: "var(--panel, #fff)", color: "inherit", fontSize: 13, lineHeight: 1.45, fontFamily: "Consolas, 'Courier New', monospace" }} />
      </section> : <>
        <div className="documentPreviewHeader"><div><b>Extracted content preview</b><small>Read-only view of the text indexed for this document</small></div>{documentContent && <span>{documentContent.chunks?.length ?? 0} chunks</span>}</div>
        <div className="documentPreview" aria-live="polite">
          {documentContentLoading ? <p className="documentPreviewState"><LoaderCircle className="spin" size={15} /> Loading indexed content…</p> : documentContentError ? <p className="documentPreviewError">{documentContentError}</p> : documentContent?.chunks?.length ? documentContent.chunks.map((chunk, index) => {
            const chunkText = getChunkText(chunk);
            const page = chunk?.page ?? chunk?.page_number;
            return <article className="previewChunk" key={chunk?.id || chunk?.chunk_id || `${selectedDocument}-${index}`}><div className="previewChunkHeader"><b>Chunk {index + 1}</b>{page != null && <span>Page {page}</span>}</div><p>{chunkText || "Text content is not available in the returned chunk fields."}</p></article>;
          }) : documentContent ? <p className="documentPreviewState">No indexed text chunks were returned for this document.</p> : <p className="documentPreviewState">Document content has not been loaded.</p>}
        </div>
      </>}
      <div className="modalfoot"><button className="secondary" type="button" onClick={() => onRefreshPreview(selectedDocument)}><RefreshCw size={14} /> Refresh preview</button><button className="primary" type="button" onClick={onClose}>Close</button></div>
    </div>
  </div>;
}
