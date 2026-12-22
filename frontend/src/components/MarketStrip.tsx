"use client";

import { useEffect, useState } from "react";
import { usePoll } from "@/lib/hooks";

type Session = { market: string; open: boolean; next_change: string | null };
const SHOW: [string, string][] = [["LSE", "London"], ["NYSE", "New York"], ["NSE", "India"], ["CRYPTO", "Crypto"]];

function until(iso: string | null, now: number): string {
  if (!iso) return "";
  const m = Math.max(0, Math.round((new Date(iso).getTime() - now) / 60000));
  const d = Math.floor(m / 1440), h = Math.floor((m % 1440) / 60), mm = m % 60;
  return d ? `${d}d ${h}h` : h ? `${h}h ${mm}m` : `${mm}m`;
}

/** "London: open, closes in 2h 10m · New York: opens in 4h" so it's obvious why something isn't trading. */
export default function MarketStrip() {
  const { data } = usePoll<{ sessions: Session[] }>("/api/market/status", 60000);
  const [now, setNow] = useState(Date.now());
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 30000); return () => clearInterval(t); }, []);
  if (!data) return null;
  return (
    <div className="shrink-0 border-b border-[var(--glass-line)] bg-[var(--glass)]">
      <div className="max-w-[1100px] mx-auto px-5 h-8 flex items-center gap-6 text-[12.5px]">
        <span className="text-faint">Markets</span>
        {SHOW.map(([key, label]) => {
          const s = data.sessions.find((x) => x.market === key);
          if (!s) return null;
          return (
            <span key={key} className="flex items-center gap-1.5">
              <span className={`w-1.5 h-1.5 rounded-full ${s.open ? "bg-up" : "bg-faint"}`} />
              <span className={s.open ? "text-txt" : "text-dim"}>{label}</span>
              <span className="text-faint">
                {key === "CRYPTO" ? "open 24/7" : s.open ? `open, closes in ${until(s.next_change, now)}` : `opens in ${until(s.next_change, now)}`}
              </span>
            </span>
          );
        })}
      </div>
    </div>
  );
}
