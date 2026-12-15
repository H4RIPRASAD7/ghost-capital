"use client";

import { useEffect, useState } from "react";

export type Theme = "dark" | "light";
const KEY = "pt_theme";

export function readTheme(): Theme {
  try { return localStorage.getItem(KEY) === "light" ? "light" : "dark"; } catch { return "dark"; }
}

/** Dark (default) or light colours. The choice is applied to <html data-theme> and remembered in this browser. */
export function useTheme(): [Theme, (t: Theme) => void] {
  const [t, setT] = useState<Theme>("dark");
  useEffect(() => {
    setT(readTheme());
    const on = (e: Event) => setT((e as CustomEvent).detail);
    window.addEventListener("pt-theme", on);
    return () => window.removeEventListener("pt-theme", on);
  }, []);
  const set = (v: Theme) => {
    try { localStorage.setItem(KEY, v); } catch {}
    document.documentElement.dataset.theme = v;
    window.dispatchEvent(new CustomEvent("pt-theme", { detail: v }));
  };
  return [t, set];
}

/** Colours for the canvas charts, read from the active theme's CSS variables. */
export function chartColors() {
  const cs = typeof window !== "undefined" ? getComputedStyle(document.documentElement) : null;
  const v = (n: string, d: string) => (cs?.getPropertyValue(n).trim() || d);
  return {
    bg: v("--chart-bg", "#0d1117"), text: v("--color-dim", "#8592a3"), grid: v("--chart-grid", "#141a22"),
    border: v("--color-line", "#1f2733"), faint: v("--color-faint", "#56627a"),
  };
}
