"use client";

import Link from "next/link";
import { Suspense, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { usePoll } from "@/lib/hooks";
import { dt, pct, px, tone, vol } from "@/lib/format";
import { Empty, Panel } from "@/components/ui";

type Stmt = { periods: string[]; rows: { label: string; values: (number | null)[]; yoy_pct: (number | null)[] }[] };

function big(v: number | null | undefined) {
  if (v === null || v === undefined) return "—";
  const a = Math.abs(v), s = v < 0 ? "-" : "";
  if (a >= 1e12) return s + (a / 1e12).toFixed(2) + "T";
  if (a >= 1e9) return s + (a / 1e9).toFixed(2) + "B";
  if (a >= 1e6) return s + (a / 1e6).toFixed(1) + "M";
  return v.toLocaleString("en-US", { maximumFractionDigits: 2 });
}

function Statement({ s, ccy }: { s?: Stmt; ccy?: string }) {
  if (!s?.periods.length) return <Empty>Not available from the data provider.</Empty>;
  return (
    <table className="tbl">
      <thead><tr><th>{ccy || ""}</th>{s.periods.map((p) => <th key={p}>{p}</th>)}</tr></thead>
      <tbody>{s.rows.map((r) => (
        <tr key={r.label}><td>{r.label}</td>{r.values.map((v, i) => (
          <td key={i} className="num">{r.label.includes("EPS") ? px(v, 2) : big(v)}
            {r.yoy_pct[i] != null && <span className={`ml-1 text-[11px] ${tone(r.yoy_pct[i])}`}>{pct(r.yoy_pct[i])}</span>}</td>))}</tr>))}
      </tbody>
    </table>
  );
}

function Bars({ s, label }: { s?: Stmt; label: string }) {
  const row = s?.rows.find((r) => r.label === label);
  if (!row) return null;
  const vals = [...row.values].reverse(), per = [...(s!.periods)].reverse();
  const max = Math.max(...vals.map((v) => Math.abs(v || 0)), 1);
  return (
    <div className="p-2">
      <div className="lbl mb-1">{label}</div>
      <div className="flex items-end gap-2 h-24">
        {vals.map((v, i) => (
          <div key={i} className="flex-1 flex flex-col items-center justify-end h-full">
            <span className="num text-[11px] text-dim">{big(v)}</span>
            <div className={(v || 0) >= 0 ? "bg-acc w-full" : "bg-down w-full"} style={{ height: `${Math.abs(v || 0) / max * 70}%` }} />
            <span className="num text-[10.5px] text-faint mt-0.5">{per[i].slice(0, 7)}</span>
          </div>))}
      </div>
    </div>
  );
}

function Fundamentals() {
  const sp = useSearchParams(), router = useRouter();
  const symbol = (sp.get("symbol") || "AAPL").toUpperCase();
  const { data, error } = usePoll<any>(`/api/research/fundamentals/${encodeURIComponent(symbol)}`, 0);
  const [tab, setTab] = useState("income_annual");
  const s = data?.stats || {};
  const ratio = (k: string, d = 2) => (s[k] == null ? "—" : Number(s[k]).toFixed(d));
  const STATS: [string, string][] = [
    ["Market cap", s.market_cap ? "$" + big(s.market_cap) : "—"], ["Enterprise value", s.enterprise_value ? "$" + big(s.enterprise_value) : "—"],
    ["P/E (ttm)", ratio("pe")], ["Forward P/E", ratio("forward_pe")], ["PEG", ratio("peg")], ["Price / book", ratio("price_to_book")],
    ["Price / sales", ratio("price_to_sales")], ["EV / EBITDA", ratio("ev_to_ebitda")], ["EPS (ttm)", ratio("eps")], ["Forward EPS", ratio("forward_eps")],
    ["Revenue growth", pct(s.revenue_growth)], ["Earnings growth", pct(s.earnings_growth)], ["Gross margin", pct(s.gross_margin, false)],
    ["Operating margin", pct(s.operating_margin, false)], ["Net margin", pct(s.profit_margin, false)], ["ROE", pct(s.roe, false)], ["ROA", pct(s.roa, false)],
    ["Debt / equity (%)", ratio("debt_to_equity", 1)], ["Current ratio", ratio("current_ratio")], ["Quick ratio", ratio("quick_ratio")],
    ["Dividend yield", pct(s.dividend_yield, false)], ["Payout ratio", pct(s.payout_ratio, false)], ["Free cash flow", s.free_cash_flow ? "$" + big(s.free_cash_flow) : "—"],
    ["Beta", ratio("beta")], ["52w high / low", `${px(s.week52_high)} / ${px(s.week52_low)}`], ["Avg volume", vol(s.avg_volume)],
  ];
  return (
    <div className="p-2 grid grid-cols-12 gap-2">
      <div className="col-span-12 panel flex items-center gap-4 px-3 py-2">
        <input className="inp w-32 num uppercase" defaultValue={symbol} key={symbol}
          onKeyDown={(e) => e.key === "Enter" && router.push(`/fundamental?symbol=${encodeURIComponent((e.target as HTMLInputElement).value.trim().toUpperCase())}`)} />
        <div className="text-[15px] font-semibold">{data?.profile?.name || symbol}</div>
        <div className="text-dim">{[data?.profile?.sector, data?.profile?.industry, data?.profile?.country].filter(Boolean).join(" · ")}</div>
        <div className="flex-1" />
        <Link href={`/terminal?symbol=${symbol}`} className="btn">Chart / trade</Link>
        <span className="text-faint text-[11.5px]">{data ? `${data.source} · retrieved ${dt(data.retrieved_at)}` : ""}</span>
      </div>
      {error && <div className="col-span-12 panel p-3 text-down">{error}</div>}
      {!data && !error && <div className="col-span-12 panel"><Empty>Loading fundamentals for {symbol}…</Empty></div>}
      {data && <>
        <Panel className="col-span-8" title="Business">
          <div className="p-3 text-dim leading-relaxed max-h-[180px] overflow-auto">{data.profile.summary || "No description from the data provider."}</div>
          <div className="px-3 pb-2 text-faint text-[12px]">{data.profile.employees ? `${data.profile.employees.toLocaleString()} employees · ` : ""}
            {data.profile.website ? <a className="text-acc" href={data.profile.website} target="_blank" rel="noreferrer">{data.profile.website}</a> : null}
            {data.profile.currency ? ` · reports in ${data.profile.currency}` : ""}</div>
        </Panel>
        <Panel className="col-span-4" title="Analyst estimates" right={<span className="text-faint">where available</span>}>
          <div className="p-3 grid grid-cols-2 gap-y-1.5 num text-[12px]">
            <span className="text-dim">Consensus</span><span>{s.recommendation ? String(s.recommendation).replace("_", " ").toUpperCase() : "—"}</span>
            <span className="text-dim">Analysts</span><span>{s.analyst_count ?? "—"}</span>
            <span className="text-dim">Target mean</span><span>{px(s.target_mean)}</span>
            <span className="text-dim">Target range</span><span>{px(s.target_low)} – {px(s.target_high)}</span>
          </div>
          <div className="px-3 pb-2 text-faint text-[11.5px]">Third-party opinions reported by Yahoo, not advice.</div>
        </Panel>
        <Panel className="col-span-12" title="Ratios & valuation (ttm)" right={<span className="text-faint">{data.stats_note}</span>}>
          <div className="grid grid-cols-6">
            {STATS.map(([k, v]) => <div key={k} className="px-3 py-1.5 border-b border-r border-line"><div className="lbl">{k}</div><div className="num">{v}</div></div>)}
          </div>
        </Panel>
        <Panel className="col-span-12" title="Trends (annual)">
          <div className="grid grid-cols-4">
            <Bars s={data.income_annual} label="Total Revenue" /><Bars s={data.income_annual} label="Net Income" />
            <Bars s={data.income_annual} label="Diluted EPS" /><Bars s={data.cashflow_annual} label="Free Cash Flow" />
          </div>
        </Panel>
        <Panel className="col-span-9" title={<span className="flex -my-1.5">{[["income_annual", "Income (annual)"], ["income_quarterly", "Income (quarterly)"], ["balance_annual", "Balance sheet"], ["cashflow_annual", "Cash flow"]].map(([k, l]) =>
          <button key={k} className="tab" data-on={tab === k} onClick={() => setTab(k)}>{l}</button>)}</span>} right={<span className="text-faint">period end dates · % = change vs prior period</span>} bodyClass="overflow-auto">
          <Statement s={data[tab]} ccy={data.profile.currency} />
        </Panel>
        <Panel className="col-span-3" title="Dividend history" bodyClass="overflow-auto max-h-[360px]">
          {!data.dividends.length ? <Empty>No dividends on record.</Empty> : (
            <table className="tbl"><thead><tr><th>Ex-date</th><th>Amount</th></tr></thead>
              <tbody>{[...data.dividends].reverse().map((d: any) => <tr key={d.date}><td className="num">{d.date}</td><td className="num">{d.amount.toFixed(4)}</td></tr>)}</tbody></table>)}
        </Panel>
      </>}
    </div>
  );
}

export default function Page() { return <Suspense><Fundamentals /></Suspense>; }
