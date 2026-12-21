import { BookOpen, FileText } from "lucide-react";
import React from "react";

export default function SourceReferences({ sources, documentViewUrl, documentDownloadUrl }) {
  return <div className="sourcebox">
    <div className="sourceboxHeader"><BookOpen size={14} /><strong>Sources</strong><span className="sourceCount">{sources.length} {sources.length === 1 ? "document" : "documents"}</span></div>
    <div className="sourceList">{sources.map((source) => <div className="sourceItem" key={source.name}>
      <span className="sourceName">{/\.pdf$/i.test(source.name) ? <a href={documentViewUrl(source.name, source.pages[0] || 1)} target="_blank" rel="noopener noreferrer" title={`Open ${source.name}`}><FileText size={13} /> {source.name}</a> : <a href={documentDownloadUrl(source.name)} target="_blank" rel="noopener noreferrer" title={`Open or download ${source.name}`}><FileText size={13} /> {source.name}</a>}</span>
      <span className="sourcePages">{source.pages.length > 0 && /\.(pdf|docx)$/i.test(source.name) ? <><span className="sourcePageLabel">Pages </span>{source.pages.map((page, pageIndex) => <React.Fragment key={`${source.name}-page-${page}`}>{pageIndex > 0 && ", "}<a className="sourcePageLink" href={documentViewUrl(source.name, page)} target="_blank" rel="noopener noreferrer" title={`Open ${source.name}, page ${page}`}>{page}</a></React.Fragment>)}</> : source.pages.length > 0 ? `Pages ${source.pages.join(", ")}` : source.chunks.length > 0 ? `Chunks ${source.chunks.join(", ")}` : "Referenced source"}</span>
    </div>)}</div>
  </div>;
}
