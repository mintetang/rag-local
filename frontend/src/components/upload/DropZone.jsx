import { FileUp } from "lucide-react";

export default function DropZone({ dragActive, uploading, onChooseFile, onDragEnter, onDragOver, onDragLeave, onDrop }) {
  return (
    <div className={`drop ${dragActive ? "dragActive" : ""} ${uploading ? "dropDisabled" : ""}`}
      role="button" tabIndex={uploading ? -1 : 0} aria-label="Choose files or drop documents to upload"
      onClick={onChooseFile}
      onKeyDown={(event) => { if ((event.key === "Enter" || event.key === " ") && !uploading) { event.preventDefault(); onChooseFile(); } }}
      onDragEnter={onDragEnter} onDragOver={onDragOver} onDragLeave={onDragLeave} onDrop={onDrop}>
      <span className="dropIcon"><FileUp size={22} /></span>
      <div><b>Drop documents here</b><p>or <span className="browseText">browse files</span> from your computer</p></div>
      <small>PDF, DOCX, TXT and Markdown · Multiple files supported</small>
    </div>
  );
}
