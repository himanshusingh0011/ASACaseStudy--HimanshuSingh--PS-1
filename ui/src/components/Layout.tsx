import { useEffect, useState, type ReactNode } from "react";
import { NavLink, useLocation, useNavigate } from "react-router-dom";
import { BarChart3, Database, History, Inbox, Layers, RotateCcw, Scale, Search, Upload, WifiOff } from "lucide-react";
import { api } from "../api/client";
import { useApp, useFetch, type Pace } from "../lib/app-state";
import { Picker } from "./Picker";

export function Mark({ size = 26 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 26 26" aria-hidden="true">
      <rect width="26" height="26" rx="8" fill="#111111" />
      <circle cx="10" cy="13" r="4.2" fill="none" stroke="#FFFFFF" strokeWidth="1.6" />
      <rect x="14.6" y="8.8" width="5.6" height="8.4" rx="1.6" fill="#F2A38F" />
    </svg>
  );
}

const NAV = [
  { to: "/", label: "Process invoice", icon: Upload, end: true },
  { to: "/scenarios", label: "Scenario library", icon: Layers },
  { to: "/queues", label: "Work queues", icon: Inbox, badge: true },
  { to: "/dashboard", label: "Dashboard", icon: BarChart3 },
  { to: "/history", label: "Run history", icon: History },
  { to: "/reference", label: "Vendors & POs", icon: Database },
  { to: "/rules", label: "Rules & policies", icon: Scale },
];

function ExtractionStatus({ compact }: { compact?: boolean }) {
  const { config, online, replay } = useApp();
  const mode = replay ? "replay" : config?.extraction_mode ?? "…";
  const gemini = config?.providers.gemini;
  const text = online === false ? "backend offline"
    : replay ? "replay (offline answers)"
    : `${mode} · ${gemini ? "Gemini connected" : "no live AI key"}`;
  const color = online === false ? "#C2410C" : replay || !gemini ? "#B7791F" : "#1F8A5B";
  const halo = online === false ? "#FDECE4" : replay || !gemini ? "#FDF3E1" : "#E8F5EE";
  const dot = <span aria-hidden="true" style={{ width: 7, height: 7, borderRadius: "50%", background: color, boxShadow: `0 0 0 3px ${halo}`, flex: "0 0 7px" }} />;
  if (compact) {
    return (
      <span title={`${text} · rules ${config?.rules_version ?? ""}`} className="mono" style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 6, fontSize: 10, color: "var(--muted)" }}>
        {dot}{replay ? "replay" : mode}
      </span>
    );
  }
  return (
    <div style={{ border: "1px solid var(--line)", borderRadius: 12, background: "#FFFFFF", padding: 12, display: "flex", flexDirection: "column", gap: 8 }}>
      <span className="eyebrow">Extraction</span>
      <span style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13 }}>{dot}{text}</span>
      <span className="mono" style={{ fontSize: 11.5, color: "var(--muted)" }}>rules {config?.rules_version ?? "—"}</span>
    </div>
  );
}

function Sidebar({ rail }: { rail: boolean }) {
  const { bump, version } = useApp();
  const queues = useFetch(() => api.queues(), []);
  const waiting = queues.data ? Object.values(queues.data).reduce((n, l) => n + (l?.length ?? 0), 0) : 0;
  const navigate = useNavigate();
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  void version;

  const reset = async () => {
    setBusy(true);
    try { await api.reset(); bump(); navigate("/"); } finally { setBusy(false); setConfirm(false); }
  };

  if (rail) {
    return (
      <aside className="sidebar rail">
        <nav aria-label="Main" style={{ height: "100%", display: "flex", flexDirection: "column", alignItems: "center", gap: 4, padding: "18px 0 16px" }}>
          <NavLink to="/" aria-label="Invoice Agent home" style={{ display: "flex", padding: "0 0 18px" }}><Mark size={28} /></NavLink>
          {NAV.map(({ to, label, icon: Icon, end, badge }) => (
            <NavLink key={to} to={to} end={end} aria-label={label} title={label} className={({ isActive }) => `rail-item${isActive ? " on" : ""}`}>
              <Icon size={18} strokeWidth={1.5} />
              {badge && waiting > 0 && <span aria-hidden="true" style={{ position: "absolute", top: 6, right: 6, width: 7, height: 7, borderRadius: "50%", background: "#4F46E5" }} />}
            </NavLink>
          ))}
          <div style={{ flex: 1 }} />
          <ExtractionStatus compact />
        </nav>
      </aside>
    );
  }

  return (
    <aside className="sidebar">
      <nav aria-label="Main" style={{ height: "100%", display: "flex", flexDirection: "column", gap: 2, padding: "20px 14px 16px" }}>
        <NavLink to="/" style={{ display: "flex", alignItems: "center", gap: 10, padding: "4px 8px 24px", textDecoration: "none", color: "var(--ink)" }}>
          <Mark />
          <span style={{ display: "flex", flexDirection: "column", lineHeight: 1.2 }}>
            <span style={{ fontSize: 15, fontWeight: 600, letterSpacing: "-0.02em" }}>Invoice Agent</span>
            <span style={{ fontSize: 11.5, color: "var(--muted)" }}>for Halden Manufacturing</span>
          </span>
        </NavLink>
        <span className="eyebrow" style={{ padding: "0 10px 6px" }}>Workspace</span>
        {NAV.map(({ to, label, icon: Icon, end, badge }) => (
          <NavLink key={to} to={to} end={end} className={({ isActive }) => `nav-item${isActive ? " on" : ""}`}>
            <Icon size={17} strokeWidth={1.5} />
            <span style={{ flex: 1 }}>{label}</span>
            {badge && waiting > 0 && <span className="mono" style={{ fontSize: 11, padding: "0 7px", lineHeight: "18px", borderRadius: 999, background: "#EEF0FE", color: "#4338CA" }}>{waiting}</span>}
          </NavLink>
        ))}
        <div style={{ flex: 1, minHeight: 24 }} />
        <ExtractionStatus />
        {!confirm ? (
          <button type="button" onClick={() => setConfirm(true)} style={{ marginTop: 8, display: "flex", alignItems: "center", gap: 8, background: "none", border: 0, padding: "8px 10px", fontSize: 13, color: "var(--muted)", cursor: "pointer", borderRadius: 8, textAlign: "left" }}>
            <RotateCcw size={15} strokeWidth={1.5} />Reset demo data
          </button>
        ) : (
          <div role="alertdialog" aria-label="Reset demo data" style={{ marginTop: 8, border: "1px solid var(--line)", borderRadius: 10, background: "#FFFFFF", padding: 10, display: "flex", flexDirection: "column", gap: 8, fontSize: 12.5, color: "var(--muted-2)" }}>
            <span>Clear every run and put the invoice history back to its starting state?</span>
            <span style={{ display: "flex", gap: 6 }}>
              <button type="button" className="btn btn-dark" style={{ height: 30, padding: "0 12px", fontSize: 12.5 }} disabled={busy} onClick={reset}>{busy ? "Resetting…" : "Reset"}</button>
              <button type="button" className="btn btn-light" style={{ height: 30, padding: "0 12px", fontSize: 12.5 }} onClick={() => setConfirm(false)}>Cancel</button>
            </span>
          </div>
        )}
      </nav>
    </aside>
  );
}

export function PaceControl() {
  const { pace, setPace } = useApp();
  return (
    <div role="group" aria-label="Demo pace" style={{ display: "flex", alignItems: "center", gap: 10 }}>
      <span className="eyebrow">Demo pace</span>
      <div className="seg">
        {(["instant", "normal", "presentation"] as Pace[]).map((p) => (
          <button key={p} type="button" aria-pressed={pace === p} onClick={() => setPace(p)}>{p[0].toUpperCase() + p.slice(1)}</button>
        ))}
      </div>
    </div>
  );
}

function TopBar({ title }: { title: string }) {
  const { setPickerOpen } = useApp();
  const navigate = useNavigate();
  const [q, setQ] = useState("");
  return (
    <header className="topbar">
      <span style={{ fontSize: 15, fontWeight: 500, letterSpacing: "-0.01em" }}>{title}</span>
      <div style={{ flex: 1 }} />
      <form role="search" onSubmit={(e) => { e.preventDefault(); navigate(`/history?q=${encodeURIComponent(q)}`); }}
        style={{ display: "flex", alignItems: "center", gap: 8, height: 36, padding: "0 8px 0 12px", border: "1px solid var(--line)", borderRadius: 999, background: "var(--panel)", width: 320, maxWidth: "100%", color: "var(--muted)" }}>
        <Search size={16} strokeWidth={1.5} aria-hidden="true" />
        <input type="search" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search by invoice number, vendor or PO" placeholder="Invoice number, vendor or file"
          style={{ border: 0, background: "transparent", flex: 1, font: "inherit", fontSize: 13.5, color: "var(--ink)", minWidth: 0, outline: "none" }} />
        <button type="button" onClick={() => setPickerOpen(true)} title="Choose a test invoice" className="mono"
          style={{ fontSize: 11, color: "var(--muted)", border: "1px solid #E2E2E2", borderRadius: 6, padding: "1px 6px", background: "#FFFFFF", cursor: "pointer" }}>Ctrl K</button>
      </form>
      <PaceControl />
    </header>
  );
}

function OfflineBanner() {
  const { online, retry } = useApp();
  if (online !== false) return null;
  return (
    <div role="alert" style={{ margin: "16px 24px 0", display: "flex", alignItems: "center", gap: 12, padding: "12px 16px", borderRadius: 12, background: "#FDECE4", color: "#8A2D08", fontSize: 13.5 }}>
      <WifiOff size={16} strokeWidth={1.8} />
      <span style={{ flex: 1 }}>
        <b style={{ fontWeight: 600 }}>The backend can’t be reached.</b> Reconnecting on its own every 10 seconds.{" "}
        {/^(localhost|127\.0\.0\.1)$/.test(location.hostname)
          ? <>Start it with <span className="mono">python -m uvicorn app.api.main:app --port 8000</span>.</>
          : "A free host can take up to a minute to wake after being idle."}
      </span>
      <button type="button" className="btn btn-light" style={{ height: 30 }} onClick={retry}>Retry</button>
    </div>
  );
}

const TITLES: Record<string, string> = {
  "/": "Process invoice", "/scenarios": "Scenario library", "/queues": "Work queues", "/dashboard": "Dashboard",
  "/history": "Run history", "/reference": "Vendors & POs", "/rules": "Rules & policies",
};

export function Layout({ children }: { children: ReactNode }) {
  const loc = useLocation();
  const isRun = loc.pathname.startsWith("/runs/");
  const title = isRun ? "Process invoice" : TITLES[loc.pathname] ?? "Invoice Agent";
  useEffect(() => { window.scrollTo(0, 0); }, [loc.pathname]);
  useEffect(() => { document.title = `${title} · Invoice Agent`; }, [title]);
  return (
    <div className="app">
      <Sidebar rail={isRun} />
      <div className="main">
        <TopBar title={title} />
        <OfflineBanner />
        {children}
      </div>
      <Picker />
    </div>
  );
}
