import type {
  AppConfig, Dashboard, Mode, PageSize, QueueItem, QueueName, Reference, RuleInfo, RunResult, RunRow, Sample,
} from "./types";

// Same origin by default (FastAPI serves the built UI); in dev, Vite proxies /api to :8000.
export const API_BASE: string = (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, "") ?? "";

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(API_BASE + path, init);
  } catch {
    throw new ApiError(0, "The backend can't be reached.");
  }
  if (!res.ok) {
    let msg = res.statusText;
    try { msg = (await res.json()).detail ?? msg; } catch { /* not json */ }
    throw new ApiError(res.status, typeof msg === "string" ? msg : JSON.stringify(msg));
  }
  return res.json() as Promise<T>;
}

const modeQ = (mode?: Mode | null) => (mode ? `?mode=${mode}` : "");

export interface Started { run_id: string; filename: string; source: string; events: string; result: string }

export const api = {
  health: () => req<{ ok: boolean; rules_version: string }>("/api/health"),
  config: () => req<AppConfig>("/api/config"),
  rules: () => req<Record<string, RuleInfo>>("/api/rules"),
  samples: () => req<Sample[]>("/api/samples"),
  runs: (limit = 200) => req<RunRow[]>(`/api/runs?limit=${limit}`),
  run: (id: string) => req<RunResult | { run_id: string; status: "running" | "failed"; error?: string }>(`/api/runs/${id}`),
  dashboard: () => req<Dashboard>("/api/dashboard"),
  queues: () => req<Partial<Record<QueueName, QueueItem[]>>>("/api/queues"),
  reference: () => req<Reference>("/api/reference"),
  pages: (id: string) => req<PageSize[]>(`/api/runs/${id}/pages`),
  reset: () => req<{ ok: boolean; ledger_size: number }>("/api/admin/reset", { method: "POST" }),
  runSample: (file: string, mode?: Mode | null) =>
    req<Started>(`/api/runs/sample/${encodeURIComponent(file)}${modeQ(mode)}`, { method: "POST" }),
  upload: (file: File, mode?: Mode | null) => {
    const body = new FormData();
    body.append("file", file);
    return req<Started>(`/api/runs${modeQ(mode)}`, { method: "POST", body });
  },
  pageUrl: (id: string, page: number, dpi = 110) => `${API_BASE}/api/runs/${id}/pages/${page}.png?dpi=${dpi}`,
  eventsUrl: (id: string) => `${API_BASE}/api/runs/${id}/events`,
  fileUrl: (id: string) => `${API_BASE}/api/runs/${id}/file`,
};

/** Wait for a run to finish by polling (used by "Run all", where no live view is open). */
export async function waitForRun(id: string, timeoutMs = 120_000): Promise<RunResult> {
  const t0 = Date.now();
  for (;;) {
    const r = await api.run(id);
    if ((r as RunResult).status === "finished") return r as RunResult;
    if ((r as any).status === "failed") throw new ApiError(500, (r as any).error ?? "Run failed");
    if (Date.now() - t0 > timeoutMs) throw new ApiError(504, "Run did not finish in time");
    await new Promise((ok) => setTimeout(ok, 250));
  }
}
