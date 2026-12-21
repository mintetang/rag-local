import { LoaderCircle, Sparkles } from "lucide-react";
import SourceReferences from "./SourceReferences";

export default function ChatMessageList({ messages, busy, renderMessageMarkdown, groupMessageSources, documentViewUrl, documentDownloadUrl }) {
  return <div className="messages">
    {messages.map((message, index) => <div className={`msg ${message.role}`} key={message.id || index}>
      <div className="avatar">{message.role === "assistant" ? <Sparkles size={16} /> : "U"}</div>
      <div className="msgbody"><label>{message.role === "assistant" ? "Local RAG" : "You"}</label><div className="msgtext">{renderMessageMarkdown(message.content)}</div>
        {message.sources?.length > 0 && <SourceReferences sources={groupMessageSources(message.sources)} documentViewUrl={documentViewUrl} documentDownloadUrl={documentDownloadUrl} />}
      </div>
    </div>)}
    {busy && <div className="msg assistant"><div className="avatar"><Sparkles size={16} /></div><div className="msgbody"><label>Local RAG</label><p className="loading"><LoaderCircle className="spin" size={16} /> Searching and generating…</p></div></div>}
  </div>;
}
