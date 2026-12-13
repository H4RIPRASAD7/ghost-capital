"use client";

import { useEffect, useState } from "react";

export type Mode = "simple" | "pro";
const KEY = "pt_mode";

export function readMode(): Mode {
  try { return localStorage.getItem(KEY) === "pro" ? "pro" : "simple"; } catch { return "simple"; }
}

/** Simple mode (plain-English pages for beginners) or Pro mode (the full terminal). Simple is the default. */
export function useMode(): [Mode, (m: Mode) => void] {
  const [m, setM] = useState<Mode>("simple");
  useEffect(() => {
    setM(readMode());
    const on = (e: Event) => setM((e as CustomEvent).detail);
    window.addEventListener("pt-mode", on);
    return () => window.removeEventListener("pt-mode", on);
  }, []);
  const set = (v: Mode) => { try { localStorage.setItem(KEY, v); } catch {} window.dispatchEvent(new CustomEvent("pt-mode", { detail: v })); };
  return [m, set];
}

export const homeFor = (m: Mode) => (m === "simple" ? "/simple" : "/dashboard");
