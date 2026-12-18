export default function AppShell({ sidebar, header, mobileBottomNav, overlays, children }) {
  return (
    <div className="shell">
      {sidebar}
      <main>
        {header}
        {children}
      </main>
      {mobileBottomNav}
      {overlays}
    </div>
  );
}
