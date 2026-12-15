"use client";

import { useEffect, useState } from "react";

/** Red bar when the backend (prices, orders, robots) stops answering. The launcher restarts it within seconds,
 *  so the bar only appears after two failed checks in a row and disappears as soon as it is back. */
export default function OfflineBanner() {
  const [fails, setFails] = useState(0);
  useEffect(() => {
    let alive = true;
    const check = async () => {
      try {
        const r = await fetch("/api/health", { cache: "no-store" });
        if (alive) setFails(r.ok ? 0 : (f) => f + 1);
      } catch {
        if (alive) setFails((f) => f + 1);
      }
    };
    check();
    const t = setInterval(check, 10000);
    return () => { alive = false; clearInterval(t); };
  }, []);
  if (fails < 2) return null;
  return (
    <div className="shrink-0 bg-down/90 text-white text-[13px] px-4 py-1.5 flex items-center gap-3">
      <span className="font-semibold">Ghost Capital's engine isn't responding.</span>
      <span className="opacity-90">Prices, orders and robots are on hold. It restarts itself within a few seconds; if this bar stays, run start.bat.</span>
    </div>
  );
}
