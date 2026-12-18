import { FileText } from "lucide-react";

export default function FavoritesPage({ selectTab }) {
  return (
    <section className="docpage favoritesPage">
      <div className="heading"><div><h1>Favorites</h1><p>Favorite documents will appear here.</p></div></div>
      <div className="emptyState"><FileText size={24} /><b>No favorites yet</b><p>Document favorites are not available in this version.</p><button className="secondary" onClick={() => selectTab("docs")}>Browse documents</button></div>
    </section>
  );
}
