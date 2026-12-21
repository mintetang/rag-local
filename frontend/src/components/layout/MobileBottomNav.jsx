import { Sparkles, Search, FileUp, BookOpen, Menu, Clock3 } from "lucide-react";

export default function MobileBottomNav({ tab, selectTab, openSearch, onOpenMore }) {
  return (
    <nav className="mobileBottomNav" aria-label="Primary navigation">
      <button className={tab === "home" ? "bottomNavItem active" : "bottomNavItem"} onClick={() => selectTab("home")}><Sparkles size={19} /><span>Home</span></button>
      <button className={tab === "docs" ? "bottomNavItem active" : "bottomNavItem"} onClick={openSearch}><Search size={19} /><span>Search</span></button>
      <button className={tab === "upload" ? "bottomNavItem active" : "bottomNavItem"} onClick={() => selectTab("upload")}><FileUp size={19} /><span>Upload</span></button>
      <button className={tab === "favorites" ? "bottomNavItem active" : "bottomNavItem"} onClick={() => selectTab("favorites")}><BookOpen size={19} /><span>Favorites</span></button>
      <button className={tab === "searchHistory" ? "bottomNavItem active" : "bottomNavItem"} onClick={() => selectTab("searchHistory")}><Clock3 size={19} /><span>History</span></button>
      <button className="bottomNavItem" onClick={onOpenMore}><Menu size={19} /><span>More</span></button>
    </nav>
  );
}
