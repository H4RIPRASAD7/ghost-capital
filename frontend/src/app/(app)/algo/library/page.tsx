"use client";

import Link from "next/link";
import { usePoll } from "@/lib/hooks";
import type { Catalog } from "@/components/Algo";
import { Empty, Panel } from "@/components/ui";
import { useState } from "react";
import Icon from "@/components/Icon";
import { MARKETS, TESTED, playsFor, type MarketKey } from "@/lib/playbook";

export default function Library() {
  const { data } = usePoll<Catalog>("/api/algo/strategies", 0);
  const [mk, setMk] = useState<MarketKey>("us");
  const plays = playsFor(mk);
  const m = MARKETS.find((x) => x.key === mk)!;
  const pct = (v: number) => `${v >= 0 ? "+" : ""}${v.toFixed(1)}%`;
  return (
    <div className="p-2 grid grid-cols-2 gap-2">
      <Panel className="col-span-2" title="Market playbooks: best 4 strategies per market (daily bars)" right={<span className="flex border border-line2">
        {MARKETS.map((x) => <button key={x.key} onClick={() => setMk(x.key)} className={`px-2 text-[12px] ${mk === x.key ? "bg-acc/30 text-txt" : "text-faint hover:text-txt"}`}>{x.short}</button>)}</span>}>
        <div className="p-3 space-y-2">
          <p className="text-dim text-[12.5px]">{m.note} Basket: <span className="num">{m.symbols.join(", ")}</span>. Chosen on {TESTED.pick} backtests (average across the basket, fees and taxes included, 100% of equity per symbol), then checked on {TESTED.check}. Past performance does not guarantee future results.</p>
          {!plays.length ? <Empty>Not tested yet.</Empty> : (
            <table className="tbl"><thead><tr><th>#</th><th className="!text-left">Strategy</th><th>CAGR {TESTED.pick}</th><th>CAGR {TESTED.check}</th><th>Buy &amp; hold</th><th>Sharpe</th><th>Max drawdown</th><th>Trades / yr</th><th /></tr></thead>
              <tbody>{plays.map((p) => (
                <tr key={p.id}><td className="num">{p.stats.rank}</td>
                  <td className="!text-left"><span className="font-semibold inline-flex items-center gap-1.5"><Icon name={p.icon} size={14} className="text-acc" />{p.name}</span><div className="text-faint text-[12px] !whitespace-normal max-w-[460px]">{p.what}</div></td>
                  <td className={`num ${p.stats.isCagr >= 0 ? "text-up" : "text-down"}`}>{pct(p.stats.isCagr)}</td>
                  <td className={`num ${p.stats.cagr >= 0 ? "text-up" : "text-down"}`}>{pct(p.stats.cagr)}</td>
                  <td className="num text-dim">{pct(p.stats.bhCagr)}</td><td className="num">{p.stats.sharpe.toFixed(2)}</td>
                  <td className="num text-down">{p.stats.dd.toFixed(0)}%</td><td className="num">{p.stats.tradesPerYear.toFixed(1)}</td>
                  <td><span className="flex gap-1 justify-end">
                    <Link className="btn !py-0.5" href={`/algo/backtest?strategy=${p.strategy}`}>Backtest</Link>
                    <Link className="btn !py-0.5 !border-acc/60 !text-acc" href={`/algo/builder?strategy=${p.strategy}&preset=${p.id}`}>Set up robot</Link></span></td></tr>))}</tbody></table>)}
        </div>
      </Panel>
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
            {s.key === "custom" && <p className="text-faint text-[12px]">Build the rules in the <Link className="text-acc" href="/strategy">Strategy Lab</Link> first, then pick them here.</p>}
          </div>
        </Panel>))}
    </div>
  );
}
