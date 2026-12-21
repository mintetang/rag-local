import { FileText, LoaderCircle, Search } from "lucide-react";
import DocumentRow from "./DocumentRow";

export default function DocumentList({ docs, visibleDocs, contentSearchBusy, searchTerm, contentResultsBySource, normalizedSearchTerm, onOpenDocument, onRename, onEditText, onDelete, editDisabled, deletingSource, downloadUrl }) {
  if (docs.length === 0) return <div className="emptyState"><FileText size={24} /><b>No documents yet</b><p>Upload a PDF, Word, text or Markdown file to build your knowledge base.</p></div>;
  if (visibleDocs.length === 0 && contentSearchBusy) return <div className="searchStatus"><LoaderCircle className="spin" size={16} /> Searching filenames and document content…</div>;
  if (visibleDocs.length === 0) return <div className="emptyState"><Search size={24} /><b>No matching documents</b><p>Try a different search or filter.</p></div>;
  return <div className="compactDocumentList">{visibleDocs.map((doc) => {
    const name = doc.source || doc.name || "Untitled document";
    const match = contentResultsBySource.get(name);
    const filenameMatched = Boolean(normalizedSearchTerm && name.toLocaleLowerCase().includes(normalizedSearchTerm));
    return <DocumentRow key={name} doc={doc} searchTerm={searchTerm} match={match} filenameMatched={filenameMatched}
      onOpenDocument={onOpenDocument} onRename={onRename} onEditText={onEditText} onDelete={onDelete}
      editDisabled={editDisabled} deletingSource={deletingSource} downloadUrl={downloadUrl} />;
  })}</div>;
}
