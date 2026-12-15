"use client";

import { useState } from "react";
import { usePoll } from "@/lib/hooks";
import { ago } from "@/lib/format";
import MiniChart from "@/components/MiniChart";
import { Empty, Panel } from "@/components/ui";

const TOPICS = [["all", "All"], ["earnings", "Earnings"], ["central_bank", "Central banks"], ["inflation", "Inflation"], ["employment", "Employment"]] as const;

export default function News() {
  const [sym, setSym] = useState("");
  const [topic, setTopic] = useState("all");
  const [showSent, setShowSent] = useState(false);
  const { data: news, error } = usePoll<any>(`/api/research/news${sym ? `?symbol=${encodeURIComponent(sym)}` : ""}`, 300000);
  const { data: macro } = usePoll<any>("/api/research/macro", 0);
  const { data: earn } = usePoll<any>("/api/research/earnings", 0);
  const [sel, setSel] = useState<string>("CPIAUCSL");
  const items = (news?.items || []).filter((n: any) => topic === "all" || n.topics.includes(topic));
  const chosen = macro?.indicators.find((i: any) => i.id === sel);
  const today = new Date().toISOString().slice(0, 10);

  return (
    <div className="p-2 grid grid-cols-12 gap-2">
      <Panel className="col-span-7" bodyClass="overflow-auto max-h-[calc(100vh-130px)]"
        title={<span className="flex -my-1.5">{TOPICS.map(([k, l]) => <button key={k} className="tab" data-on={topic === k} onClick={() => setTopic(k)}>{l}</button>)}</span>}
        right={<span className="flex items-center gap-2">
          <input className="inp !py-0.5 w-28 num uppercase" placeholder="Symbol" onKeyDown={(e) => e.key === "Enter" && setSym((e.target as HTMLInputElement).value.trim().toUpperCase())} />
          {sym && <button className="text-faint" onClick={() => setSym("")}>✕ {sym}</button>}
          <label className="flex items-center gap-1 text-dim"><input type="checkbox" checked={showSent} onChange={(e) => setShowSent(e.target.checked)} />sentiment</label>
        </span>}>
        {error && <div className="p-3 text-down">{error}</div>}
        {!news && !error && <Empty>Loading headlines…</Empty>}
        {news && !items.length && <Empty>No headlines{news.errors?.length ? ` (${news.errors.join("; ")})` : ""}.</Empty>}
        {items.map((n: any) => (
          <a key={n.id} href={n.link || "#"} target="_blank" rel="noreferrer noopener" className="block px-3 py-2 border-b border-line hover:bg-panel2">
            <div className="flex items-start gap-2">
              <div className="flex-1">
                <div className="text-txt leading-snug">{n.title}</div>
                <div className="text-faint text-[11.5px] mt-0.5">{n.publisher} · {n.time ? ago(n.time) : ""}{n.related?.length ? ` · ${n.related.slice(0, 4).join(", ")}` : ""}
                  {n.topics.map((t: string) => <span key={t} className="ml-1.5 border border-line2 px-1">{t.replace("_", " ")}</span>)}</div>
              </div>
              {showSent && <span title={n.sentiment.method} className={`num text-[11px] border px-1 ${n.sentiment.label === "positive" ? "text-up border-up/40" : n.sentiment.label === "negative" ? "text-down border-down/40" : "text-dim border-line2"}`}>{n.sentiment.label}?</span>}
            </div>
          </a>))}
        <div className="p-2 text-faint text-[11.5px]">{news?.source}. Headlines link to the publisher. {showSent && news?.sentiment_note}</div>
      </Panel>

      <div className="col-span-5 flex flex-col gap-2">
        <Panel title="Economic data" right={<span className="text-faint">{macro?.source}</span>}>
          {!macro ? <Empty>Loading…</Empty> : (
            <>
              <table className="tbl"><thead><tr><th>Indicator</th><th>Latest</th><th>Prior</th><th>As of</th></tr></thead>
                <tbody>{macro.indicators.map((i: any) => (
                  <tr key={i.id} onClick={() => setSel(i.id)} className={`cursor-pointer ${sel === i.id ? "bg-navy/50" : ""}`}>
                    <td title={`FRED series ${i.id}`}>{i.label}</td>
                    {i.status === "OK" ? <>
                      <td className="num">{fmt(i.latest, i.unit)}</td><td className="num text-dim">{fmt(i.previous, i.unit)}</td><td className="num text-faint">{i.latest_date}</td></>
                      : <td colSpan={3} className="text-down text-[12px]">unavailable</td>}
                  </tr>))}</tbody></table>
              {chosen?.history && <div className="p-2"><div className="lbl mb-1">{chosen.label} · last 24 obs. · FRED {chosen.id}</div>
                <MiniChart height={150} series={[{ name: chosen.id, color: "#86a9d9", data: chosen.history.map((h: any) => ({ time: Date.parse(h.date) / 1000, value: h.value })) }]} /></div>}
            </>)}
        </Panel>
        <Panel title="Central bank decisions" right={<span className="text-faint">Fed target range changes (FRED DFEDTARU)</span>}>
          {!macro?.rate_decisions?.length ? <Empty>Unavailable.</Empty> : (
            <table className="tbl"><thead><tr><th>Effective</th><th>Upper bound</th><th>Change</th></tr></thead>
              <tbody>{macro.rate_decisions.map((r: any) => <tr key={r.date}><td className="num">{r.date}</td><td className="num">{r.upper_bound.toFixed(2)}%</td>
                <td className={`num ${r.change_bp > 0 ? "text-down" : "text-up"}`}>{r.change_bp > 0 ? "+" : ""}{r.change_bp} bp</td></tr>)}</tbody></table>)}
        </Panel>
        <Panel title="Earnings calendar" right={<span className="text-faint">tracked US stocks · {earn?.source}</span>} bodyClass="overflow-auto max-h-[260px]">
          {!earn ? <Empty>Loading…</Empty> : !earn.items.length ? <Empty>No dates returned.</Empty> : (
            <table className="tbl"><thead><tr><th>Date</th><th>Symbol</th><th>EPS est.</th><th>Revenue est.</th></tr></thead>
              <tbody>{earn.items.filter((e: any) => e.date >= today).map((e: any) => <tr key={e.symbol}><td className="num">{e.date}</td><td className="num font-semibold">{e.symbol}</td>
                <td className="num">{e.eps_estimate != null ? Number(e.eps_estimate).toFixed(2) : "—"}</td>
                <td className="num">{e.revenue_estimate ? "$" + (e.revenue_estimate / 1e9).toFixed(2) + "B" : "—"}</td></tr>)}</tbody></table>)}
        </Panel>
      </div>
    </div>
  );
}

function fmt(v: number | null, unit: string) {
  if (v === null || v === undefined) return "—";
  if (unit === "%") return v.toFixed(2) + "%";
  if (unit === "k jobs") return (v > 0 ? "+" : "") + Math.round(v) + "k";
  return Math.round(v).toLocaleString();
}
