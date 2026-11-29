import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { api } from "../api/client";
import type { AppConfig, RuleInfo, Sample } from "../api/types";

export type Pace = "instant" | "normal" | "presentation";

/** Minimum time each stage stays on screen, so cached runs (milliseconds) can be followed on a recording. */
export const PACE_MS: Record<Pace, { stage: number; decision: number }> = {
  instant: { stage: 0, decision: 0 },
  normal: { stage: 250, decision: 350 },
  presentation: { stage: 700, decision: 1000 },
};

interface AppState {
  config: AppConfig | null;
  rules: Record<string, RuleInfo>;
  samples: Sample[];
  online: boolean | null;
  pace: Pace;
  setPace: (p: Pace) => void;
  replay: boolean;
  setReplay: (v: boolean) => void;
  /** bumps whenever history changes (a run finished, a reset), so pages refetch */
  version: number;
  bump: () => void;
  retry: () => void;
  pickerOpen: boolean;
  setPickerOpen: (v: boolean) => void;
}

const Ctx = createContext<AppState | null>(null);

const stored = <T,>(key: string, fallback: T): T => {
  try { const v = localStorage.getItem(key); return v ? (JSON.parse(v) as T) : fallback; } catch { return fallback; }
};

export function AppStateProvider({ children }: { children: ReactNode }) {
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [rules, setRules] = useState<Record<string, RuleInfo>>({});
  const [samples, setSamples] = useState<Sample[]>([]);
  const [online, setOnline] = useState<boolean | null>(null);
  const [pace, setPaceState] = useState<Pace>(() => stored<Pace>("ia.pace", "normal"));
  const [replay, setReplayState] = useState<boolean>(() => stored<boolean>("ia.replay", false));
  const [version, setVersion] = useState(0);
  const [attempt, setAttempt] = useState(0);
  const [pickerOpen, setPickerOpen] = useState(false);

  useEffect(() => {
    let alive = true;
    Promise.all([api.config(), api.rules(), api.samples()])
      .then(([c, r, s]) => { if (alive) { setConfig(c); setRules(r); setSamples(s); setOnline(true); } })
      .catch(() => alive && setOnline(false));
    return () => { alive = false; };
  }, [attempt]);

  // Keep checking the backend so a server that stops mid-demo shows the banner, and the app
  // reconnects (and refreshes every page's data) as soon as it is back.
  const onlineRef = useRef(online);
  onlineRef.current = online;
  useEffect(() => {
    const id = window.setInterval(() => {
      if (document.hidden) return;
      api.health()
        .then(() => { if (onlineRef.current === false) { setAttempt((a) => a + 1); setVersion((v) => v + 1); } })
        .catch(() => setOnline(false));
    }, 10_000);
    return () => window.clearInterval(id);
  }, []);

  const setPace = useCallback((p: Pace) => { setPaceState(p); localStorage.setItem("ia.pace", JSON.stringify(p)); }, []);
  const setReplay = useCallback((v: boolean) => { setReplayState(v); localStorage.setItem("ia.replay", JSON.stringify(v)); }, []);
  const bump = useCallback(() => setVersion((v) => v + 1), []);
  const retry = useCallback(() => setAttempt((a) => a + 1), []);

  // Ctrl/Cmd+K opens the test-invoice picker from anywhere.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); setPickerOpen(true); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const value = useMemo<AppState>(() => ({
    config, rules, samples, online, pace, setPace, replay, setReplay, version, bump, retry, pickerOpen, setPickerOpen,
  }), [config, rules, samples, online, pace, setPace, replay, setReplay, version, bump, retry, pickerOpen]);

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useApp(): AppState {
  const v = useContext(Ctx);
  if (!v) throw new Error("useApp outside AppStateProvider");
  return v;
}

/** Fetch something and refetch when history changes. */
export function useFetch<T>(fn: () => Promise<T>, deps: unknown[] = []) {
  const { version } = useApp();
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    let alive = true;
    setLoading(true);
    fn().then((d) => { if (alive) { setData(d); setError(null); } })
      .catch((e) => alive && setError(e.message ?? String(e)))
      .finally(() => alive && setLoading(false));
    return () => { alive = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [version, ...deps]);
  return { data, error, loading };
}

/** Scenario code for a file name, from the bundled samples ("EC1_apex_….pdf" → "EC1"). */
export function useScenarioOf() {
  const { samples } = useApp();
  return useCallback((filename?: string | null) => samples.find((s) => s.file === filename) ?? null, [samples]);
}
