"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, wsUrl } from "./api";
import type { Quote } from "./types";

/** Fetch a path now and every `ms` milliseconds. Returns data, error and a manual reload. */
export function usePoll<T>(path: string | null, ms = 10000) {
  // Data is tagged with the path it came from, so a view never renders another endpoint's data.
  const [state, setState] = useState<{ path: string | null; data: T | null; error: string | null }>({ path, data: null, error: null });
  const alive = useRef(true);
  const load = useCallback(async () => {
    if (!path) return;
    try {
      const d = await api<T>(path);
      if (alive.current) setState({ path, data: d, error: null });
    } catch (e: any) {
      if (alive.current) setState((s) => ({ path, data: s.path === path ? s.data : null, error: e.message || "request failed" }));
    }
  }, [path]);
  useEffect(() => {
    alive.current = true;
    load();
    const id = ms > 0 ? setInterval(load, ms) : undefined;
    return () => { alive.current = false; if (id) clearInterval(id); };
  }, [load, ms]);
  const fresh = state.path === path;
  return { data: fresh ? state.data : null, error: fresh ? state.error : null, reload: load };
}

// ---- shared quote stream: one WebSocket, many subscribers; polling fallback ----
type Listener = (q: Record<string, Quote>) => void;
const subs = new Map<number, { symbols: string[]; fn: Listener }>();
let nextId = 1;
let ws: WebSocket | null = null;
let pollTimer: ReturnType<typeof setInterval> | null = null;
let wsFailures = 0;
const cache: Record<string, Quote> = {};

function allSymbols() {
  const s = new Set<string>();
  subs.forEach((v) => v.symbols.forEach((x) => s.add(x)));
  return [...s];
}

function broadcast(data: Record<string, Quote>) {
  Object.assign(cache, data);
  subs.forEach((v) => {
    const part: Record<string, Quote> = {};
    v.symbols.forEach((s) => { if (cache[s]) part[s] = cache[s]; });
    v.fn(part);
  });
}

async function pollOnce() {
  const syms = allSymbols();
  if (!syms.length) return;
  try { broadcast(await api<Record<string, Quote>>(`/api/market/quotes?symbols=${encodeURIComponent(syms.join(","))}`)); } catch {}
}

function ensureTransport() {
  if (typeof window === "undefined") return;
  const syms = allSymbols();
  if (wsFailures < 3) {
    if (!ws || ws.readyState > 1) {
      ws = new WebSocket(wsUrl());
      ws.onopen = () => { wsFailures = 0; ws?.send(JSON.stringify({ subscribe: allSymbols() })); };
      ws.onmessage = (ev) => { try { const m = JSON.parse(ev.data); if (m.type === "quotes") broadcast(m.data); } catch {} };
      ws.onclose = () => { wsFailures++; ws = null; if (subs.size) setTimeout(ensureTransport, 3000); };
    } else if (ws.readyState === 1) {
      ws.send(JSON.stringify({ subscribe: syms }));
    }
  } else if (!pollTimer) {
    pollTimer = setInterval(pollOnce, 10000);
  }
}

export function useQuotes(symbols: string[]): Record<string, Quote> {
  const key = symbols.join(",");
  const [quotes, setQuotes] = useState<Record<string, Quote>>(() => {
    const init: Record<string, Quote> = {};
    symbols.forEach((s) => { if (cache[s]) init[s] = cache[s]; });
    return init;
  });
  useEffect(() => {
    if (!symbols.length) return;
    const id = nextId++;
    subs.set(id, { symbols, fn: setQuotes });
    // immediate snapshot over REST so the screen is not empty while the socket connects
    api<Record<string, Quote>>(`/api/market/quotes?symbols=${encodeURIComponent(key)}`).then(broadcast).catch(() => {});
    ensureTransport();
    return () => { subs.delete(id); if (!subs.size && pollTimer) { clearInterval(pollTimer); pollTimer = null; } };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  return quotes;
}
