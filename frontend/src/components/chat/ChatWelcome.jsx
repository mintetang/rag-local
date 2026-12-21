import { BookOpen, Search, Sparkles } from "lucide-react";

export default function ChatWelcome({ selectedChatTask, onSelectTask }) {
  return <div className="welcome chatWelcome">
    <div className="welicon"><Sparkles /></div>
    <span className="chatEyebrow">GENERAL AI CHAT</span>
    <h1>Ask your documents.</h1>
    <p>Choose a starting point. Responses use your selected document scope and cite available evidence.</p>
    <div className="chatTaskGrid">
      <button type="button" className={selectedChatTask === "summarize" ? "chatTaskCard selected" : "chatTaskCard"} aria-pressed={selectedChatTask === "summarize"} onClick={() => onSelectTask("summarize")}>
        <span className="chatTaskIcon"><BookOpen size={18} /></span><span><b>Summarize &amp; Extract Key Points</b><small>Get an evidence-based summary, findings, figures, risks, and recommendations.</small></span>
      </button>
      <button type="button" className={selectedChatTask === "find" ? "chatTaskCard selected" : "chatTaskCard"} aria-pressed={selectedChatTask === "find"} onClick={() => onSelectTask("find")}>
        <span className="chatTaskIcon"><Search size={18} /></span><span><b>Find Specific Information</b><small>Locate facts, dates, figures, technical details, and cited passages.</small></span>
      </button>
      <button type="button" className={selectedChatTask === "analyze" ? "chatTaskCard selected" : "chatTaskCard"} aria-pressed={selectedChatTask === "analyze"} onClick={() => onSelectTask("analyze")}>
        <span className="chatTaskIcon"><Sparkles size={18} /></span><span><b>Analyze &amp; Explain</b><small>Explain concepts, compare information, and analyze implications with evidence.</small></span>
      </button>
    </div>
  </div>;
}
