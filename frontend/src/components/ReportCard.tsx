"use client";

import { TESTED } from "@/lib/playbook";
import type { PlayStat } from "@/lib/playbook-stats";

export default function ReportCard({ s }: { s: PlayStat }) {
  const sign = (v: number) => `${v >= 0 ? "+" : ""}${v.toFixed(1)}%`;
  return (
    <>
    <div className="grid grid-cols-3 gap-2 mt-2 pt-2 border-t border-line text-[12px]">
      <div><div className="text-faint">Per year, {TESTED.check}</div><div className={`num text-[14px] ${s.cagr >= 0 ? "text-up" : "text-down"}`}>{sign(s.cagr)}</div></div>
      <div><div className="text-faint">Just holding</div><div className="num text-[14px] text-dim">{sign(s.bhCagr)}</div></div>
      <div><div className="text-faint">Worst drop</div><div className="num text-[14px] text-down">{s.dd.toFixed(0)}%</div></div>
    </div>
    {s.weak && <div className="text-warn text-[11.5px] mt-1">Weak in testing: kept so this market has 4 choices, but it did not pass both checks.</div>}
    </>
  );
}
