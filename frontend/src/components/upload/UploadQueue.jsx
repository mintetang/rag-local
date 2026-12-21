import { AlertCircle, CheckCircle2, File, LoaderCircle } from "lucide-react";

export default function UploadQueue({ items, uploading, onClear, onOpenDocument }) {
  if (!items.length) return null;
  return <div className="uploadQueue" aria-live="polite">
    <div className="queueHeader">
      <div>
        <b>Upload activity</b>
        <small>{uploading
          ? `${items.filter((item) => item.status === "success").length} indexed · ${items.filter((item) => item.status === "error").length} failed · ${items.filter((item) => ["queued", "uploading", "indexing"].includes(item.status)).length} remaining`
          : `${items.filter((item) => item.status === "success").length} indexed · ${items.filter((item) => item.status === "error").length} failed · ${items.length} total`}</small>
      </div>
      {!uploading && <button className="textButton" onClick={onClear}>Clear activity</button>}
    </div>
    {items.map((item) => <div className={`uploadItem uploadItem-${item.status}`} key={item.id}>
      <span className="fileIcon"><File size={17} /></span>
      <div className="uploadInfo">
        {item.status === "success" ? <button type="button" title={`View details for ${item.name}`} onClick={() => onOpenDocument(item.name)} style={{ display: "inline", padding: 0, border: 0, background: "transparent", color: "var(--primary, #2563eb)", font: "inherit", fontWeight: 600, textAlign: "left", textDecoration: "underline", textUnderlineOffset: 3, cursor: "pointer" }}>{item.name}</button> : <b title={item.name}>{item.name}</b>}
        <small>{item.size ? `${(item.size / 1024).toFixed(0)} KB · ` : ""}{item.message}</small>
        {(item.status === "uploading" || item.status === "indexing") && <div className="uploadProgressTrack" role="progressbar" aria-label={`Upload progress for ${item.name}`} aria-valuemin="0" aria-valuemax="100" aria-valuenow={item.progress || 0}><span className={item.status === "indexing" ? "uploadProgressBar indexing" : "uploadProgressBar"} style={{ width: `${item.progress || 0}%` }} /></div>}
      </div>
      {item.status === "uploading" || item.status === "indexing" || item.status === "queued" ? <LoaderCircle className="spin statusIcon" size={17} /> : item.status === "success" ? <CheckCircle2 className="statusIcon successIcon" size={18} /> : <AlertCircle className="statusIcon errorIcon" size={18} />}
    </div>)}
  </div>;
}
