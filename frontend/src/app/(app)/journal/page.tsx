"use client";

import { useEffect, useState } from "react";
import { api, getToken } from "@/lib/api";
import { usePoll } from "@/lib/hooks";
import { dt, money, pct, px, qty, tone } from "@/lib/format";
import { Empty, Panel } from "@/components/ui";

const FIELDS: [string, string][] = [["rationale", "Why I took the trade"], ["entry_conditions", "Entry conditions"],
  ["exit_reasoning", "Why I exited"], ["mistakes", "Mistakes"], ["lessons", "Lessons learned"]];

function Shot({ name }: { name: string }) {
  const [src, setSrc] = useState<string | null>(null);
  useEffect(() => {
    let url: string | null = null;
    fetch(`/api/journal/screenshots/${name}`, { headers: { Authorization: `Bearer ${getToken()}` } })
      .then((r) => r.blob()).then((b) => { url = URL.createObjectURL(b); setSrc(url); }).catch(() => {});
    return () => { if (url) URL.revokeObjectURL(url); };
  }, [name]);
  return src ? <a href={src} target="_blank" rel="noreferrer"><img src={src} alt="trade screenshot" className="h-24 border border-line2" /></a> : <div className="h-24 w-32 bg-panel2" />;
}

export default function Journal() {
  const { data: rows, reload } = usePoll<any[]>("/api/journal", 0);
  const [period, setPeriod] = useState<"week" | "month">("week");
  const { data: rep } = usePoll<any>(`/api/journal/report?period=${period}`, 0);
  const [sel, setSel] = useState<number | null>(null);
  const [form, setForm] = useState<any>({});
  const [msg, setMsg] = useState<string | null>(null);
  const cur = rows?.find((r) => r.closed_position_id === sel);
  useEffect(() => { if (rows?.length && sel === null) setSel(rows[0].closed_position_id); }, [rows, sel]);
  useEffect(() => { setForm(cur?.journal ? { ...cur.journal, tags: (cur.journal.tags || []).join(", ") } : { rating: null, setup: "", tags: "" }); setMsg(null); }, [sel, cur?.journal]);

  const save = async () => {
    const body = { ...Object.fromEntries(FIELDS.map(([k]) => [k, form[k] || ""])), setup: form.setup || null,
      rating: form.rating ? Number(form.rating) : null, tags: String(form.tags || "").split(",").map((s: string) => s.trim()).filter(Boolean) };
    try { await api(`/api/journal/${sel}`, { method: "PUT", body }); setMsg("Saved."); reload(); } catch (e: any) { setMsg(e.message); }
  };
  const upload = async (f: File) => {
    const fd = new FormData(); fd.append("file", f);
    const r = await fetch(`/api/journal/${sel}/screenshots`, { method: "POST", body: fd, headers: { Authorization: `Bearer ${getToken()}` } });
    if (!r.ok) setMsg((await r.json()).detail); else reload();
  };

  return (
    <div className="p-2 grid grid-cols-12 gap-2">
      <Panel className="col-span-5" title="Closed trades (auto-recorded)" bodyClass="overflow-auto max-h-[calc(100vh-420px)] min-h-[200px]">
        {!rows ? <Empty>Loading…</Empty> : !rows.length ? <Empty>Close a position and it appears here automatically.</Empty> : (
          <table className="tbl"><thead><tr><th>Exit</th><th>Symbol</th><th>Dir</th><th>Net P&L</th><th>%</th><th>Notes</th></tr></thead>
            <tbody>{rows.map((r) => (
              <tr key={r.closed_position_id} onClick={() => setSel(r.closed_position_id)} className={`cursor-pointer ${sel === r.closed_position_id ? "bg-navy/60" : ""}`}>
                <td className="num text-dim">{dt(r.exit_time)}</td><td className="num font-semibold">{r.symbol}</td><td>{r.direction}</td>
                <td className={`num ${tone(r.net_pnl)}`}>{money(r.net_pnl, true)}</td><td className={`num ${tone(r.return_pct)}`}>{pct(r.return_pct)}</td>
                <td>{r.journal ? "✓" : <span className="text-faint">—</span>}</td></tr>))}</tbody></table>)}
      </Panel>

      <Panel className="col-span-7" title={cur ? `${cur.symbol} · ${cur.direction} ${qty(cur.quantity)}` : "Journal entry"} right={cur && <span className="num text-dim">
        {px(cur.entry_price)} → {px(cur.exit_price)} · {dt(cur.entry_time)} → {dt(cur.exit_time)} · costs {money(cur.commissions)}{cur.strategy ? ` · ${cur.strategy}` : ""}</span>}
        bodyClass="overflow-auto max-h-[calc(100vh-420px)] min-h-[200px]">
        {!cur ? <Empty>Pick a trade.</Empty> : (
          <div className="p-3 space-y-2">
            <div className="grid grid-cols-3 gap-2">
              <label><div className="lbl mb-1">Setup</div><input className="inp w-full" value={form.setup || ""} onChange={(e) => setForm({ ...form, setup: e.target.value })} placeholder="e.g. breakout" /></label>
              <label><div className="lbl mb-1">Execution rating</div><select className="inp w-full" value={form.rating || ""} onChange={(e) => setForm({ ...form, rating: e.target.value })}>
                <option value="">—</option>{[1, 2, 3, 4, 5].map((n) => <option key={n} value={n}>{"★".repeat(n)}</option>)}</select></label>
              <label><div className="lbl mb-1">Tags (comma separated)</div><input className="inp w-full" value={form.tags || ""} onChange={(e) => setForm({ ...form, tags: e.target.value })} /></label>
            </div>
            {FIELDS.map(([k, l]) => <label key={k} className="block"><div className="lbl mb-1">{l}</div>
              <textarea className="inp w-full h-14" value={form[k] || ""} onChange={(e) => setForm({ ...form, [k]: e.target.value })} /></label>)}
            <div>
              <div className="lbl mb-1">Screenshots (PNG/JPEG/WebP, max 5 MB)</div>
              <div className="flex flex-wrap gap-2 items-center">
                {(cur.journal?.screenshots || []).map((s: string) => (
                  <div key={s} className="relative"><Shot name={s} />
                    <button className="absolute top-0 right-0 bg-black/70 px-1 text-down" onClick={async () => { await api(`/api/journal/${sel}/screenshots/${s}`, { method: "DELETE" }); reload(); }}>✕</button></div>))}
                <label className="btn cursor-pointer">+ Add image<input type="file" accept="image/png,image/jpeg,image/webp,image/gif" className="hidden" onChange={(e) => e.target.files?.[0] && upload(e.target.files[0])} /></label>
              </div>
            </div>
            <button className="btn !bg-acc/20 !border-acc/60" onClick={save}>Save entry</button>{msg && <span className="ml-2 text-dim">{msg}</span>}
          </div>)}
      </Panel>

      <Panel className="col-span-12" title={<span className="flex -my-1.5"><button className="tab" data-on={period === "week"} onClick={() => setPeriod("week")}>Weekly report</button>
        <button className="tab" data-on={period === "month"} onClick={() => setPeriod("month")}>Monthly report</button></span>} bodyClass="overflow-auto">
        {!rep?.rows.length ? <Empty>No closed trades yet.</Empty> : (
          <table className="tbl"><thead><tr><th>Period</th><th>Trades</th><th>Win rate</th><th>Net P&L</th><th>Profit factor</th><th>Avg win</th><th>Avg loss</th><th>Expectancy</th><th>Costs</th><th>Best</th><th>Worst</th><th>By strategy</th></tr></thead>
            <tbody>{rep.rows.map((r: any) => (
              <tr key={r.period}><td className="num">{r.period}</td><td className="num">{r.trades}</td><td className="num">{pct(r.win_rate, false)}</td>
                <td className={`num ${tone(r.net_pnl)}`}>{money(r.net_pnl, true)}</td><td className="num">{r.profit_factor?.toFixed(2) ?? "—"}</td>
                <td className="num text-up">{money(r.avg_win)}</td><td className="num text-down">{money(r.avg_loss)}</td>
                <td className={`num ${tone(r.expectancy)}`}>{money(r.expectancy, true)}</td><td className="num text-dim">{money(r.commissions)}</td>
                <td className="num">{r.best_symbol ? `${r.best_symbol[0]} ${money(r.best_symbol[1], true)}` : "—"}</td>
                <td className="num">{r.worst_symbol ? `${r.worst_symbol[0]} ${money(r.worst_symbol[1], true)}` : "—"}</td>
                <td className="text-dim text-[12px]">{Object.entries(r.by_strategy).map(([k, v]) => `${k}: ${money(v as number, true)}`).join(" · ")}</td></tr>))}</tbody></table>)}
      </Panel>
    </div>
  );
}
