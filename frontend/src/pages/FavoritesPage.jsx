import { FileText, LoaderCircle, MessageSquare, RefreshCw, Star, Trash2 } from "lucide-react";
import { useState } from "react";

function formatDate(value) {
  if (!value) return "";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "" : date.toLocaleDateString();
}

export default function FavoritesPage({
  favorites = [], favoritesLoading, favoritesBusy, favoritesError,
  onRefresh, onRemoveFavorite, onOpenDocument, onOpenConversation, selectTab,
}) {
  const [filter, setFilter] = useState("all");
  const filteredFavorites = favorites.filter((favorite) => filter === "all" || favorite.target_type === filter);

  return <section className="docpage favoritesPage">
    <div className="heading">
      <div><h1>Favorites</h1><p>Your saved documents and conversations.</p></div>
      <button className="secondary" type="button" onClick={onRefresh} disabled={favoritesLoading}>
        {favoritesLoading ? <LoaderCircle className="spin" size={15} /> : <RefreshCw size={15} />} Refresh
      </button>
    </div>

    <div className="favoriteFilters" role="group" aria-label="Filter favorites">
      {[["all", "All"], ["document", "Documents"], ["conversation", "Conversations"]].map(([value, label]) =>
        <button type="button" className={filter === value ? "favoriteFilter active" : "favoriteFilter"}
          aria-pressed={filter === value} key={value} onClick={() => setFilter(value)}>{label}</button>)}
    </div>

    {favoritesError && <div className="favoriteError" role="alert"><span>{favoritesError}</span><button type="button" className="secondary" onClick={onRefresh}>Try again</button></div>}

    {favoritesLoading && favorites.length === 0 ? <div className="favoriteState"><LoaderCircle className="spin" size={20} /> Loading favorites...</div>
      : filteredFavorites.length ? <div className="favoriteList">{filteredFavorites.map((favorite) => {
        const document = favorite.document;
        const conversation = favorite.conversation;
        const isDocument = favorite.target_type === "document";
        const source = document?.source || favorite.document_source;
        const title = isDocument ? source || "Document" : conversation?.title || "Untitled conversation";
        const date = formatDate(isDocument ? document?.updated_at || document?.created_at : conversation?.updated_at || conversation?.created_at);
        return <article className="favoriteItem" key={favorite.id}>
          <button type="button" className="favoriteOpen" onClick={() => isDocument ? onOpenDocument(source) : onOpenConversation(favorite.conversation_id || conversation?.id)}>
            <span className="favoriteIcon">{isDocument ? <FileText size={17} /> : <MessageSquare size={17} />}</span>
            <span className="favoriteInfo"><b title={title}>{title}</b><small>
              {isDocument ? <>{(source?.split(".").pop() || "FILE").toUpperCase()} · {document?.category_name || "General"}{document?.chunks != null ? ` · ${document.chunks} chunks` : ""}</>
                : <>Conversation{conversation?.message_count != null ? ` · ${conversation.message_count} messages` : ""}</>}
              {date ? ` · Updated ${date}` : ""}
            </small></span>
          </button>
          <button className="favoriteRemove" type="button" title="Remove from favorites" aria-label={`Remove ${title} from favorites`}
            disabled={favoritesBusy} onClick={() => onRemoveFavorite(favorite.id)}><Trash2 size={15} /></button>
        </article>;
      })}</div> : <div className="emptyState"><Star size={24} /><b>{favorites.length ? "No favorites in this view" : "No favorites yet"}</b>
        <p>{favorites.length ? "Choose another filter to see your saved items." : "Save a document or conversation to find it here."}</p>
        {!favorites.length && <button className="secondary" type="button" onClick={() => selectTab("docs")}>Browse documents</button>}
      </div>}
  </section>;
}
