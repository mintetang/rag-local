import { BookOpen } from "lucide-react";

export default function DocumentScopeSelector({ selectedSource, docs, onSelectSource, disabled }) {
  return <details className="scopeControl">
    <summary title={`Current scope: ${selectedSource || "All Documents"}`}><BookOpen size={15} /><span><small>Search scope</small><b>{selectedSource || "All Documents"}</b></span></summary>
    <div className="scopePopover"><label htmlFor="documentScope">Search within</label>
      <select id="documentScope" value={selectedSource} onChange={(event) => onSelectSource(event.target.value)} disabled={disabled}>
        <option value="">All Documents</option>
        {docs.map((doc, index) => { const name = doc.source || doc.name; return name ? <option key={`${name}-${index}`} value={name}>{name}</option> : null; })}
      </select>
      <small>{selectedSource ? "Answers are restricted to this document." : "Search across your entire knowledge base."}</small>
    </div>
  </details>;
}
