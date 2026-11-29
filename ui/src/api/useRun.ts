import { useEffect, useRef, useState } from "react";
import { api } from "./client";
import type { RunEvent, RunResult, Stage } from "./types";
import { PACE_MS, useApp } from "../lib/app-state";

export const STAGE_LIST: { key: string; name: string }[] = [
  ["S1", "Ingest"], ["S2", "Integrity"], ["S3", "Extract"], ["S4", "Ground"], ["S5", "Consistency"], ["S6", "Vendor"],
  ["S7", "PO match"], ["S8", "Duplicates"], ["S9", "Amounts"], ["S10", "Decide"], ["S11", "Record"],
].map(([key, name]) => ({ key, name }));

export interface RunView {
  filename: string | null;
  startedAt: string | null;
  stages: Stage[];               // all 11, pending ones included
  result: RunResult | null;      // set once the decision is revealed
  live: boolean;                 // true when we watched it run (animate), false for an old run
  error: string | null;
  done: boolean;
}

const pending = (): Stage[] => STAGE_LIST.map((s) => ({ ...s, status: "pending", duration_ms: 0, findings: [], summary: {} }));

/**
 * Follow a run over Server-Sent Events. Events are buffered and revealed no faster than the demo pace,
 * so a cached run that finishes in 50 ms still shows each stage ticking in on a recording.
 */
export function useRun(runId: string | undefined): RunView {
  const { pace, bump } = useApp();
  const paceRef = useRef(pace);
  paceRef.current = pace;
  const [view, setView] = useState<RunView>({ filename: null, startedAt: null, stages: pending(), result: null, live: false, error: null, done: false });

  useEffect(() => {
    if (!runId) return;
    let alive = true;
    const queue: RunEvent[] = [];
    let draining = false;
    let finished = false;
    setView({ filename: null, startedAt: null, stages: pending(), result: null, live: false, error: null, done: false });

    const sleep = (ms: number) => new Promise((ok) => setTimeout(ok, ms));
    const update = (fn: (v: RunView) => RunView) => alive && setView(fn);

    const apply = async (e: RunEvent) => {
      const p = PACE_MS[paceRef.current];
      if (e.type === "run_started") {
        update((v) => ({ ...v, filename: e.filename, startedAt: e.at, live: true }));
      } else if (e.type === "stage_started") {
        update((v) => ({ ...v, stages: v.stages.map((s) => (s.key === e.key ? { ...s, status: "running" } : s)) }));
        if (p.stage) await sleep(p.stage * 0.45);
      } else if (e.type === "stage_finished") {
        update((v) => ({ ...v, stages: v.stages.map((s) => (s.key === e.stage.key ? e.stage : s)) }));
        if (p.stage) await sleep(p.stage * 0.55);
      } else if (e.type === "run_finished") {
        const r = e.result;
        const wasLive = view_live.current;
        if (wasLive && p.decision) await sleep(p.decision);
        update((v) => ({
          ...v, filename: r.filename, startedAt: r.started_at, result: r, done: true,
          stages: STAGE_LIST.map((s) => r.stages.find((x) => x.key === s.key) ?? { ...s, status: "skipped", duration_ms: 0, findings: [], summary: {} }),
        }));
        bump();
      } else if (e.type === "run_failed") {
        update((v) => ({ ...v, error: e.error, done: true }));
      }
    };

    const view_live = { current: false };
    const drain = async () => {
      if (draining) return;
      draining = true;
      while (queue.length && alive) {
        const e = queue.shift()!;
        if (e.type === "run_started") view_live.current = true;
        await apply(e);
      }
      draining = false;
    };

    const es = new EventSource(api.eventsUrl(runId));
    const onEvent = (msg: MessageEvent) => {
      const e = JSON.parse(msg.data) as RunEvent;
      if (e.type === "run_finished" || e.type === "run_failed") { finished = true; es.close(); }
      queue.push(e);
      void drain();
    };
    for (const t of ["run_started", "stage_started", "stage_finished", "run_finished", "run_failed"]) {
      es.addEventListener(t, onEvent as EventListener);
    }
    es.onerror = () => {
      if (finished) return;
      es.close();
      // Stream unavailable (unknown run, server restarted): fall back to a plain fetch.
      api.run(runId).then((r) => {
        if ((r as RunResult).status === "finished") { queue.push({ type: "run_finished", run_id: runId, result: r as RunResult }); void drain(); }
        else update((v) => ({ ...v, error: (r as any).error ?? "Lost the connection to this run.", done: true }));
      }).catch((err) => update((v) => ({ ...v, error: err.message, done: true })));
    };
    return () => { alive = false; es.close(); };
  }, [runId, bump]);

  return view;
}
