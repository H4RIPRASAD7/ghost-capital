"use client";

import { SCAN_TESTED } from "@/lib/playbook";
import type { ScanStat } from "@/lib/scanner-stats";

/** Backtest summary for a scanner robot, with the honest comparisons next to it. */
export default function ScanReportCard({ s, listName }: { s: ScanStat; listName: string }) {
  const sign = (v: number) => `${v >= 0 ? "+" : ""}${v.toFixed(1)}%`;
  return (
    <>
      <div className="grid grid-cols-4 gap-2 mt-2 pt-2 border-t border-line text-[12px]">
        <div><div className="text-faint">Per year, {SCAN_TESTED.check}</div><div className={`num text-[14px] ${s.cagr >= 0 ? "text-up" : "text-down"}`}>{sign(s.cagr)}</div></div>
        <div><div className="text-faint">Index fund</div><div className="num text-[14px] text-dim">{sign(s.idxCagr)}</div></div>
        <div><div className="text-faint">Random picks, same rules</div><div className="num text-[14px] text-dim">{sign(s.randCagr)}</div></div>
        <div><div className="text-faint">Worst drop</div><div className="num text-[14px] text-down">{s.dd.toFixed(0)}%</div></div>
      </div>
      <div className="text-warn text-[11.5px] mt-1.5 leading-snug">
        Flattered by hindsight: it was tested on today's {listName}, which only includes companies that did well enough to
        still be in it. Real results will very likely be lower. What the test does show is that the ranking beat random picks by a wide margin.
      </div>
    </>
  );
}
