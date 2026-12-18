import { Search, FileUp, FileText, MessageSquare } from "lucide-react";

export default function HomePage({ openSearch, selectTab, health, documentCount }) {
  return (
    <section className="homePage">
      <div className="homeIntro">
        <span className="homeEyebrow">LOCAL DOCUMENT INTELLIGENCE</span>
        <h1>What would you like to do?</h1>
        <p>Search your knowledge base, add documents, or ask a question.</p>
      </div>
      <div className="taskGrid">
        <button className="taskCard" onClick={openSearch}>
          <span className="taskIcon"><Search size={20} /></span>
          <span><b>Search Documents</b><small>Find information across your indexed files.</small></span>
        </button>
        <button className="taskCard" onClick={() => selectTab("upload")}>
          <span className="taskIcon"><FileUp size={20} /></span>
          <span><b>Upload Documents</b><small>Add PDF, DOCX, TXT, or Markdown files.</small></span>
        </button>
        <button className="taskCard" onClick={() => selectTab("createText")}>
          <span className="taskIcon"><FileText size={20} /></span>
          <span><b>Create Text Documents</b><small>Write or paste text and index it as a TXT document.</small></span>
        </button>
        <button className="taskCard" onClick={() => selectTab("chat")}>
          <span className="taskIcon"><MessageSquare size={20} /></span>
          <span><b>General AI Chat</b><small>Ask questions in the existing document grounded chat.</small></span>
        </button>
      </div>
      <div className="homeStatus"><i className={health?.status === "ok" ? "dot online" : "dot"} />{health?.status === "ok" ? "Backend connected" : "Backend offline"}<span>{documentCount} indexed {documentCount === 1 ? "document" : "documents"}</span></div>
    </section>
  );
}
