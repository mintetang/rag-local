import { LoaderCircle, Sparkles } from "lucide-react";
import SourceReferences from "./SourceReferences";

export default function ChatMessageList({ messages, busy, historyLoading, onQuickAction, renderMessageMarkdown, groupMessageSources, documentViewUrl, documentDownloadUrl }) {
  return <div className="messages">
    {messages.map((message, index) => <div className={`msg ${message.role}`} key={message.id || index}>
      <div className="avatar">{message.role === "assistant" ? <Sparkles size={16} /> : "U"}</div>
      <div className="msgbody"><label>{message.role === "assistant" ? "Local RAG" : "You"}</label><div className="msgtext">{renderMessageMarkdown(message.content)}</div>
        {message.sources?.length > 0 && <SourceReferences sources={groupMessageSources(message.sources)} documentViewUrl={documentViewUrl} documentDownloadUrl={documentDownloadUrl} />}
        {message.role === "assistant" && !message.content?.startsWith("Request failed:") && <div className="chatQuickActions">
          <button type="button" className="secondary" onClick={() => onQuickAction("simplify")} disabled={busy || historyLoading}>Simplify for non-technical readers</button>
          <button type="button" className="secondary" onClick={() => onQuickAction("businessExamples")} disabled={busy || historyLoading}>Practical business examples</button>
          <button type="button" className="secondary" onClick={() => onQuickAction("traditionalChineseBrief")} disabled={busy || historyLoading}>請用中文簡要說明</button>
          <button type="button" className="secondary" onClick={() => onQuickAction("presentationBrief")} disabled={busy || historyLoading}>請整理成中文簡報</button>
        </div>}
      </div>
    </div>)}
    {busy && <div className="msg assistant"><div className="avatar"><Sparkles size={16} /></div><div className="msgbody"><label>Local RAG</label><p className="loading"><LoaderCircle className="spin" size={16} /> Searching and generating…</p></div></div>}
  </div>;
}
