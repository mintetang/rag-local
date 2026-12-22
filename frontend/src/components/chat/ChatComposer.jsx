import { LoaderCircle, Send, Sparkles, X } from "lucide-react";
import DocumentScopeSelector from "./DocumentScopeSelector";

export default function ChatComposer({ selectedChatTask, taskOptions, onSelectTask, messages, busy, recentlyUploadedSources, onDismissSuggestions, onOpenDocument, onUseDocumentSuggestion, docs, selectedSource, onSelectSource, historyLoading, composerRef, text, onTextChange, onAsk, onOpenSettings }) {
  return <div className="composerWrap">
    <aside className="chatLanguageTip" aria-label="Language tip">
      <strong>Language tip</strong>
      <span>For more reliable response language, ask your question in the language you want the answer to use.</span>
      <span lang="zh-Hant">例如：若需要繁體中文回答，請直接使用繁體中文提問。</span>
    </aside>
    {(selectedChatTask || messages.length > 0) && <div className="activeTaskRow">
      <label htmlFor="activeChatTask">{selectedChatTask ? "Active task" : "Task"}</label>
      <select id="activeChatTask" value={selectedChatTask} onChange={(event) => onSelectTask(event.target.value)} disabled={busy}>
        <option value="">General question</option>{Object.entries(taskOptions).map(([key, task]) => <option key={key} value={key}>{task.label}</option>)}
      </select>
      {selectedChatTask && <button type="button" className="clearActiveTask" onClick={() => onSelectTask("")} disabled={busy}>Clear task</button>}
    </div>}
    {recentlyUploadedSources.length > 0 && <div style={{ maxWidth: 900, margin: "0 auto 12px", padding: "12px 14px", border: "1px solid var(--border, #d9dee7)", borderRadius: 12, background: "var(--panel, #fff)" }}>
      <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 8 }}><Sparkles size={16} /><strong style={{ fontSize: 14 }}>Suggested actions</strong><span style={{ color: "var(--muted, #687386)", fontSize: 12 }}>for your newly uploaded document</span>
        <button type="button" onClick={onDismissSuggestions} aria-label="Dismiss suggested actions" style={{ marginLeft: "auto", border: 0, background: "transparent", cursor: "pointer" }}><X size={15} /></button>
      </div>
      {recentlyUploadedSources.map((source) => <div key={source} style={{ marginTop: 8 }}>
        <button type="button" onClick={() => onOpenDocument(source)} title={`View details for ${source}`} style={{ display: "inline", padding: 0, border: 0, background: "transparent", color: "var(--primary, #2563eb)", font: "inherit", fontSize: 13, fontWeight: 600, textAlign: "left", textDecoration: "underline", textUnderlineOffset: 3, cursor: "pointer", marginBottom: 6 }}>{source}</button>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 7 }}>{[["Summarize this document", `Summarize the key points in ${source}.`], ["Extract key points & actions", `Extract the key points, decisions, and action items from ${source}.`], ["Ask questions about it", `What are the main topics covered in ${source}?`], ["Find specific information", `Find the important information and evidence in ${source}.`]].map(([label, prompt]) => <button key={label} type="button" onClick={() => onUseDocumentSuggestion(source, prompt)} style={{ border: "1px solid var(--border, #d9dee7)", borderRadius: 8, padding: "7px 10px", background: "var(--surface, #f8fafc)", cursor: "pointer", fontSize: 12 }}>{label}</button>)}</div>
      </div>)}
    </div>}
    <DocumentScopeSelector selectedSource={selectedSource} docs={docs} onSelectSource={onSelectSource} disabled={busy || historyLoading} />
    <div className="composer">
      <textarea ref={composerRef} rows="1" placeholder="Ask a question about your documents…" value={text} onChange={(event) => onTextChange(event.target.value)} disabled={busy || historyLoading}
        onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); onAsk(); } }} />
      <button className={`send ${selectedChatTask === "summarize" && !text.trim() ? "sendSummary" : ""}`} disabled={(!text.trim() && selectedChatTask !== "summarize") || busy || historyLoading} onClick={onAsk} title={selectedChatTask === "summarize" && !text.trim() ? "Summarize selected documents" : "Send question"} aria-label={selectedChatTask === "summarize" && !text.trim() ? "Summarize selected documents" : "Send question"}>
        {selectedChatTask === "summarize" && !text.trim() ? <>Summarize <Send size={15} /></> : <Send size={17} />}
      </button>
    </div>
    <div className="hint">Grounded answers from your local documents<button onClick={onOpenSettings}>Retrieval settings</button></div>
  </div>;
}
