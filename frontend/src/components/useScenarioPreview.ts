import { useEffect, useRef, useState } from "react";

import { api, ApiError, unwrap, type Schemas } from "../api/client";

export type Preview = Schemas["ScenarioPreviewOut"];
type Body = Schemas["ScenarioBody"];

/** Why the numbers on the screen are not those a run started now would give. */
export type OutdatedReason = "changes" | "data" | "parameters";

export interface ScenarioPreview {
  preview: Preview | null;
  /** The values, once the preview has finished. */
  results: Schemas["ResultRow"][] | null;
  /** The changes the preview was computed for. */
  body: Body | null;
  outdated: OutdatedReason[];
  /** The request for a preview is on its way. */
  starting: boolean;
  error: unknown;
  start: () => Promise<void>;
  /** Stop the preview, or close it when it has finished; its data are deleted. */
  discard: () => void;
}

const FOLLOW_MS = 1000;
/**
 * How often a finished preview is read again. Each reading keeps it for `kept_minutes` more, and
 * tells whether the active data or the parameter set changed in the meantime.
 */
const KEEP_MS = 60_000;

/** A random (version 4) UUID; `crypto.randomUUID` exists only on https and localhost. */
function randomId(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = ((bytes[6] ?? 0) & 0x0f) | 0x40;
  bytes[8] = ((bytes[8] ?? 0) & 0x3f) | 0x80;
  const hex = [...bytes].map((b) => b.toString(16).padStart(2, "0")).join("");
  return [
    hex.slice(0, 8),
    hex.slice(8, 12),
    hex.slice(12, 16),
    hex.slice(16, 20),
    hex.slice(20),
  ].join("-");
}

/**
 * The changes as text that is equal for equal changes: keys in order, and without the empty
 * fields that the server adds when it saves a scenario.
 */
function sameText(value: unknown): string {
  function tidy(v: unknown): unknown {
    if (Array.isArray(v)) return v.map((x) => tidy(x) ?? null);
    if (typeof v !== "object" || v === null) return v ?? undefined;
    const entries = Object.entries(v)
      .map(([k, x]) => [k, tidy(x)] as const)
      .filter(([, x]) => x !== undefined && !(Array.isArray(x) && x.length === 0))
      .sort(([a], [b]) => (a < b ? -1 : 1));
    return entries.length === 0 ? undefined : Object.fromEntries(entries);
  }
  return JSON.stringify([tidy(value)]);
}

/** Delete a preview on the server; also while the browser leaves the page. */
function remove(id: string) {
  api
    .DELETE("/previews/{preview_id}", { params: { path: { preview_id: id } }, keepalive: true })
    // The server deletes a preview that nobody reads any more (ADR 0017).
    .catch(() => undefined);
}

/**
 * The preview of the changes in one open scenario editor (#157; ADR 0017, "Previews"): starts it,
 * follows it, keeps it while the editor is open and deletes it when the editor closes. A new one
 * replaces the one before.
 */
export function useScenarioPreview(
  body: Body,
  seed: number,
  config: Schemas["RunConfigIn"],
): ScenarioPreview {
  const [editorId] = useState(randomId);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [results, setResults] = useState<Schemas["ResultRow"][] | null>(null);
  const [asked, setAsked] = useState<{ body: Body; seed: number } | null>(null);
  const [changed, setChanged] = useState<OutdatedReason[]>([]);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const open = useRef(false);
  const current = useRef<string | null>(null);
  /** The latest request for a preview; closing the preview gives it up. */
  const request = useRef(0);
  const asking = useRef(false);

  // Leaving the editor, or the whole page, deletes the preview.
  useEffect(() => {
    open.current = true;
    const leave = () => {
      if (current.current) remove(current.current);
    };
    window.addEventListener("pagehide", leave);
    return () => {
      window.removeEventListener("pagehide", leave);
      open.current = false;
      leave();
      current.current = null;
    };
  }, []);

  function show(next: Preview | null) {
    current.current = next?.id ?? null;
    setPreview(next);
    setResults(null);
    setChanged([]);
  }

  async function start() {
    const mine = ++request.current;
    asking.current = true;
    setStarting(true);
    setError(null);
    try {
      const created = await unwrap(
        api.POST("/previews", { body: { editor_id: editorId, body, seed, config } }),
      );
      if (open.current && mine === request.current) {
        show(created);
        setAsked({ body, seed });
      } else {
        remove(created.id); // closed in the meantime
      }
    } catch (e) {
      if (mine === request.current) setError(e); // refused: the earlier preview stays
    } finally {
      if (mine === request.current) {
        asking.current = false;
        setStarting(false);
      }
    }
  }

  function discard() {
    request.current += 1;
    asking.current = false;
    setStarting(false);
    if (current.current) remove(current.current);
    show(null);
    setError(null);
  }

  const id = preview?.id;
  useEffect(() => {
    if (!id) return;
    const params = { path: { preview_id: id } };
    let stopped = false;
    const left = () => stopped; // a function: the value changes while a request is on its way
    let reading = false;
    let loaded = false;
    let timer: number | undefined;

    async function follow() {
      window.clearTimeout(timer);
      if (reading) return;
      reading = true;
      let wait = loaded ? KEEP_MS : FOLLOW_MS;
      try {
        const next = await unwrap(api.GET("/previews/{preview_id}", { params }));
        if (left()) return;
        if (next.status === "succeeded") {
          if (!loaded) {
            const rows = await unwrap(api.GET("/previews/{preview_id}/results", { params }));
            if (left()) return;
            setResults(rows);
            loaded = true;
          }
          setPreview(next);
          const reasons = await changedSince(next);
          if (left()) return;
          setChanged(reasons);
          wait = KEEP_MS;
        } else {
          setPreview(next);
          if (next.status !== "queued" && next.status !== "running") return;
        }
      } catch (e) {
        // Also when the next preview has arrived and this effect has not been cleaned up yet.
        if (left() || current.current !== id) return;
        if (e instanceof ApiError && e.status < 500) {
          // 404: replaced, or not read for too long; its numbers go with it.
          if (e.status === 404) show(null);
          // The one that replaces it is on its way: its disappearance is not an error.
          if (e.status !== 404 || !asking.current) setError(e);
          return;
        }
        // The server does not answer: try again.
      } finally {
        reading = false;
      }
      timer = window.setTimeout(() => void follow(), wait);
    }

    // Back to this tab: timers of a hidden tab are slow, and data change in other tabs.
    const back = () => {
      if (loaded && document.visibilityState === "visible") void follow();
    };
    document.addEventListener("visibilitychange", back);
    void follow();
    return () => {
      stopped = true;
      window.clearTimeout(timer);
      document.removeEventListener("visibilitychange", back);
    };
  }, [id]);

  const outdated: OutdatedReason[] =
    asked && (asked.seed !== seed || sameText(asked.body) !== sameText(body))
      ? ["changes", ...changed]
      : changed;
  return {
    preview,
    results,
    body: asked?.body ?? null,
    outdated,
    starting,
    error,
    start,
    discard,
  };
}

/** What a run started now would use that this preview did not: other data or other parameters. */
async function changedSince(preview: Preview): Promise<OutdatedReason[]> {
  try {
    const active = await unwrap(api.GET("/data-versions/active"));
    if (active.id !== preview.data_version_id) return ["data"];
    if (preview.parameter_set_sha256 === null) return [];
    const parameters = await unwrap(api.GET("/parameter-set"));
    return parameters.sha256 === preview.parameter_set_sha256 ? [] : ["parameters"];
  } catch {
    return []; // unknown: the next reading tells
  }
}
