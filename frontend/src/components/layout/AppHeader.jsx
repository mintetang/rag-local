import { Sparkles, Activity, Settings, Menu } from "lucide-react";

export default function AppHeader({ pageTitle, health, onOpenNavigation, onOpenSettings }) {
  return (
    <header>
      <div className="headerTitle"><button className="menuBtn" onClick={onOpenNavigation} aria-label="Open navigation"><Menu size={19} /></button>
        <strong>{pageTitle}</strong></div>
      <span className="badge"><Sparkles size={13} /> Local AI</span>
      <div className="headerRight">
        <span className={health?.status === "ok" ? "connected" : "disconnected"}>
          <Activity size={14} /> {health?.status === "ok" ? "Connected" : "Offline"}
        </span>
        <button className="settingsBtn" onClick={onOpenSettings}>
          <Settings size={15} /> Settings
        </button>
      </div>
    </header>
  );
}
