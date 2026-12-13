"use client";

import Link from "next/link";
import { usePoll } from "@/lib/hooks";
import type { Catalog } from "@/components/Algo";
import { Empty, Panel } from "@/components/ui";

export default function Library() {
  const { data } = usePoll<Catalog>("/api/algo/strategies", 0);
  return (
    <div className="p-2 grid grid-cols-2 gap-2">
      {!data && <Panel className="col-span-2" title="Strategy library"><Empty>Loading…</Empty></Panel>}
      {data?.strategies.map((s) => (
        <Panel key={s.key} title={s.name} right={<span className="flex gap-2"><Link className="btn !py-0.5" href={`/algo/backtest?strategy=${s.key}`}>Backtest</Link>
          <Link className="btn !py-0.5 !border-acc/60 !text-acc" href={`/algo/builder?strategy=${s.key}`}>Use this strategy</Link></span>}>
          <div className="p-3 space-y-2 text-[12px]">
            <p className="text-txt">{s.summary}</p>
            <div><span className="lbl mr-2">Entry</span><span className="text-dim">{s.entry_rules}</span></div>
            <div><span className="lbl mr-2">Exit</span><span className="text-dim">{s.exit_rules} Every algo also places a protective stop-loss (and optional target) with each entry.</span></div>
            <div><span className="lbl mr-2">Indicators</span><span className="num text-dim">{s.indicators.join(" · ")}</span></div>
            <table className="tbl mt-1"><thead><tr><th>Parameter</th><th>Default</th><th>Range</th></tr></thead>
              <tbody>{s.params.map((p) => <tr key={p.key}><td title={p.help}>{p.label}</td><td className="num">{p.default}</td><td className="num text-faint">{p.min} – {p.max}</td></tr>)}</tbody></table>
            {s.key === "custom" && <p className="text-faint text-[11px]">Build the rules in the <Link className="text-acc" href="/strategy">Strategy Lab</Link> first, then pick them here.</p>}
          </div>
        </Panel>))}
    </div>
  );
}
