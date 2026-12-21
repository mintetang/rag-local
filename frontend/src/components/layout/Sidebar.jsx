import {
  Sparkles, FileText, Plus, MessageSquare, RefreshCw, Pencil, Trash2, Settings, Search, FileUp, X, Star, Clock3,
} from "lucide-react";

export default function Sidebar({
  mobileNavOpen,
  onCloseMobileNav,
  tab,
  startNewChat,
  selectTab,
  openSearch,
  refreshSearchHistory,
  refreshConversations,
  conversations,
  currentConversationId,
  historyLoading,
  busy,
  openConversation,
  renameConversation,
  removeConversation,
  refresh,
  docs,
  openDocumentDetails,
  health,
  onOpenSettings,
  favorites = [], favoritesBusy, favoritesLoading, favoritesError,
  onAddConversationFavorite, onRemoveFavorite,
}) {
  return (
    <>
      {mobileNavOpen && <button className="navScrim" aria-label="Close navigation" onClick={onCloseMobileNav} />}
      <aside className={`sidebar ${mobileNavOpen ? "sidebarOpen" : ""}`}>
        <div className="brand">
          <span className="brandicon"><Sparkles /></span>
          <div><b>Local RAG</b><small>Document Intelligence</small></div>
          <button className="mobileClose" onClick={onCloseMobileNav} aria-label="Close navigation"><X size={18} /></button>
        </div>

        <button className="newchat" onClick={startNewChat}>
          <Plus size={17} /> New chat
        </button>
        <button className={tab === "home" ? "nav active" : "nav"} onClick={() => selectTab("home")}>
          <Sparkles size={17} /> Home
        </button>
        <button className={tab === "docs" ? "nav active" : "nav"} onClick={openSearch}>
          <Search size={17} /> Search Documents
        </button>
        <button className={tab === "favorites" ? "nav active" : "nav"} onClick={() => selectTab("favorites")}>
          <Star size={17} /> Favorites
        </button>
        <button className={tab === "searchHistory" ? "nav active" : "nav"} onClick={() => { selectTab("searchHistory"); refreshSearchHistory(); }}>
          <Clock3 size={17} /> Search History
        </button>
        <button className={tab === "chat" ? "nav active" : "nav"} onClick={() => selectTab("chat")}>
          <MessageSquare size={17} /> Chat
        </button>
        <button className={tab === "createText" ? "nav active" : "nav"} onClick={() => selectTab("createText")}>
          <FileText size={17} /> Create Text Documents
        </button>
        <button className={tab === "upload" ? "nav active" : "nav"} onClick={() => selectTab("upload")}>
          <FileUp size={17} /> Upload
        </button>

        <div className="kbtitle historyTitle">
          Conversation history
          <button onClick={refreshConversations} title="Refresh conversations"><RefreshCw size={14} /></button>
        </div>
        <div className="conversationList">
          {conversations.length ? conversations.map((conversation) => (
            <div
              className={`conversationItem ${currentConversationId === conversation.id ? "selected" : ""}`}
              key={conversation.id}
            >
              <button
                className="conversationOpen"
                title={conversation.title}
                onClick={() => openConversation(conversation.id)}
                disabled={historyLoading || busy}
              >
                <MessageSquare size={14} />
                <span>{conversation.title || "Untitled conversation"}</span>
              </button>
              <div className="conversationActions">
                {(() => {
                  const favorite = favorites.find((item) => item.target_type === "conversation" && item.conversation_id === conversation.id);
                  return <button title={favorite ? "Remove conversation favorite" : "Add conversation favorite"}
                    aria-label={favorite ? "Remove conversation favorite" : "Add conversation favorite"}
                    aria-pressed={Boolean(favorite)} disabled={favoritesBusy || favoritesLoading}
                    onClick={() => favorite ? onRemoveFavorite(favorite.id) : onAddConversationFavorite(conversation.id)}>
                    <Star size={13} fill={favorite ? "currentColor" : "none"} />
                  </button>;
                })()}
                <button title="Rename conversation" aria-label="Rename conversation"
                  onClick={() => renameConversation(conversation)}><Pencil size={13} /></button>
                <button title="Delete conversation" aria-label="Delete conversation"
                  onClick={() => removeConversation(conversation)}><Trash2 size={13} /></button>
              </div>
            </div>
          )) : <div className="miniDoc">No conversations yet.</div>}
          {favoritesError && <small className="favoriteActionError" role="alert">{favoritesError}</small>}
        </div>

        <div className="kbtitle">
          Knowledge base
          <button onClick={refresh} title="Refresh documents"><RefreshCw size={14} /></button>
        </div>
        <div className="miniDocs">
          {docs.map((doc, index) => {
            const source = doc.source || doc.name || "Untitled document";
            return (
              <button
                className="miniDoc miniDocButton"
                key={doc.source || doc.name || index}
                type="button"
                onClick={() => openDocumentDetails(source)}
                title={`View details for ${source}`}
                aria-label={`View details for ${source}`}
              >
                <FileText size={14} />
                <span>{source}</span>
              </button>
            );
          })}
        </div>

        <div className="sidebottom">
          <i className={health?.status === "ok" ? "dot online" : "dot"} />
          {health?.status === "ok" ? "Backend connected" : "Backend offline"}
          <button title="Settings" onClick={onOpenSettings}><Settings size={16} /></button>
        </div>
      </aside>
    </>
  );
}
