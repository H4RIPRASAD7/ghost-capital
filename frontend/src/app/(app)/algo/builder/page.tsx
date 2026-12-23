"use client";

import Link from "next/link";
import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { api } from "@/lib/api";
import { usePoll } from "@/lib/hooks";
import { AlgoControls, type AlgoT, type Catalog, LiveBanner, ParamFields, StatusPill, SymbolPicker } from "@/components/Algo";
import { Empty, Panel } from "@/components/ui";
import { MARKETS, findPlay } from "@/lib/playbook";

const RISK_FIELDS: [string, string, string][] = [
  ["risk_per_trade_pct", "Risk per trade (% of equity)", "How much equity is lost if the stop is hit"],
  ["max_order_pct", "Max order size (% of equity)", "Caps any single order's value"],
  ["max_positions", "Max open positions (this algo)", ""],
  ["max_daily_loss_pct", "Daily loss limit (% of equity)", "The algo pauses itself when hit"],
  ["budget_pct", "Budget (% of equity, 0 = no cap)", "The most this algo may have invested at once, so several algos share the account fairly"],
];

function Builder() {
  const sp = useSearchParams(), router = useRouter();
  const { data: cat } = usePoll<Catalog>("/api/algo/strategies", 0);
  const { data: accounts } = usePoll<any[]>("/api/algo/accounts", 0);
  const { data: algos, reload } = usePoll<AlgoT[]>("/api/algo/algos", 10000);
  const editId = sp.get("id") ? Number(sp.get("id")) : null;
  const editing = algos?.find((a) => a.id === editId) || null;

  const [name, setName] = useState("My algorithm");
  const [accountId, setAccountId] = useState<number | null>(null);
  const [strategy, setStrategy] = useState(sp.get("strategy") || "trend");
  const [params, setParams] = useState<Record<string, number>>({});
  const [symbols, setSymbols] = useState<string[]>(["BTC-USD", "ETH-USD"]);
  const [interval, setIntervalV] = useState("1h");
  const [direction, setDirection] = useState("long");
  const [risk, setRisk] = useState<Record<string, any>>({});
  const [msg, setMsg] = useState<{ ok: boolean; t: string } | null>(null);

  useEffect(() => { if (cat && !Object.keys(risk).length) setRisk({ ...cat.risk_defaults }); }, [cat]); // eslint-disable-line
  // ?preset=us-tf200 (from the Market playbooks): fill everything in from the tested setup
  useEffect(() => {
    const pl = findPlay(sp.get("preset"));
    if (!pl || !cat || sp.get("id")) return;
    const mk = MARKETS.find((m) => m.key === pl.market)!;
    setName(`${mk.short} ${pl.name}`); setStrategy(pl.strategy); setParams({ ...pl.params }); setSymbols([...mk.symbols]);
    setIntervalV("1d"); setDirection("long");
    setRisk({ ...cat.risk_defaults, stop_type: "atr", stop_value: pl.stop, target_value: 0 });
  }, [cat]); // eslint-disable-line
  useEffect(() => { if (accounts?.length && accountId === null) setAccountId(accounts[0].id); }, [accounts, accountId]);
  useEffect(() => {
    if (!editing) return;
    setName(editing.name); setAccountId(editing.account_id); setStrategy(editing.strategy); setParams(editing.params);
    setSymbols(editing.symbols); setIntervalV(editing.interval); setDirection(editing.direction); setRisk(editing.risk);
  }, [editing?.id]); // eslint-disable-line

  const def = cat?.strategies.find((s) => s.key === strategy);
  const locked = editing?.status === "RUNNING";

  const save = async () => {
    setMsg(null);
    const body = { name, account_id: accountId, strategy, params, symbols, interval, direction, risk };
    try {
      const a = editing ? await api<AlgoT>(`/api/algo/algos/${editing.id}`, { method: "PUT", body })
        : await api<AlgoT>("/api/algo/algos", { method: "POST", body });
      setMsg({ ok: true, t: editing ? "Saved." : "Created. Press Start when you are ready." }); reload();
      if (!editing) router.replace(`/algo/builder?id=${a.id}`);
    } catch (e: any) { setMsg({ ok: false, t: e.message }); }
  };

  if (editing?.strategy === "scanner") return (
    <div className="p-2 space-y-2">
      <LiveBanner />
      <div className="panel p-4 text-[13px] text-dim max-w-[720px]">
        <div className="text-txt font-semibold mb-1">{editing.name} is a Market Scanner</div>
        It ranks the whole {String((editing.params as Record<string, unknown>).market).toUpperCase()} list every day and holds the
        top {editing.params.top_n}. Its settings come from the scanner backtests, so it isn't edited here: turn it on or off from
        Simple mode (Robots) or the Overview page, or delete it and set up a new one.
      </div>
    </div>
  );

  return (
    <div className="p-2 space-y-2">
      <LiveBanner />
      <div className="grid grid-cols-12 gap-2">
        <Panel className="col-span-8" title={editing ? `Edit: ${editing.name}` : "New algorithm"}
          right={editing ? <span className="flex items-center gap-2"><StatusPill s={editing.status} /><AlgoControls a={editing} onDone={reload} /></span> : null}>
          {!cat ? <Empty>Loading…</Empty> : (
            <div className="p-3 space-y-3">
              {locked && <div className="text-warn">Pause or stop the algorithm to change its settings.</div>}
              <fieldset disabled={locked} className="space-y-3">
                <div className="grid grid-cols-4 gap-2">
                  <label className="col-span-2"><div className="lbl mb-1">Name</div><input className="inp w-full" value={name} onChange={(e) => setName(e.target.value)} /></label>
                  <label><div className="lbl mb-1">Paper account</div>
                    <select className="inp w-full" value={accountId ?? ""} onChange={(e) => setAccountId(Number(e.target.value))}>
                      {accounts?.map((a) => <option key={a.id} value={a.id}>{a.name} (#{a.id}, {a.margin_enabled ? "margin" : "cash"})</option>)}</select></label>
                  <label><div className="lbl mb-1">Strategy</div>
                    <select className="inp w-full" value={strategy} onChange={(e) => { setStrategy(e.target.value); setParams({}); }}>
                      {cat.strategies.map((s) => <option key={s.key} value={s.key}>{s.name}</option>)}</select></label>
                </div>
                {def && <div className="text-dim text-[12.5px] border border-line p-2"><b className="text-txt">{def.name}.</b> {def.entry_rules} {def.exit_rules}</div>}
                {strategy === "custom" && (
                  <label className="block"><div className="lbl mb-1">Strategy Lab rules</div>
                    <select className="inp w-72" value={params.lab_strategy_id ?? ""} onChange={(e) => setParams({ ...params, lab_strategy_id: Number(e.target.value) })}>
                      <option value="">Choose…</option>{cat.lab_strategies.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}</select>
                    {!cat.lab_strategies.length && <span className="ml-2 text-faint">None saved yet: build one in the <Link className="text-acc" href="/strategy">Strategy Lab</Link>.</span>}</label>)}
                {def && <div><div className="lbl mb-1.5">Parameters</div><ParamFields defs={def.params} values={params} onChange={setParams} /></div>}
                <div><div className="lbl mb-1.5">Instruments to trade (USD, UK and India stocks/ETFs, crypto)</div><SymbolPicker value={symbols} onChange={setSymbols} /></div>
                <div className="grid grid-cols-4 gap-2">
                  <label><div className="lbl mb-1">Bar timeframe</div>
                    <select className="inp w-full" value={interval} onChange={(e) => setIntervalV(e.target.value)}>{cat.intervals.map((i) => <option key={i}>{i}</option>)}</select></label>
                  <label><div className="lbl mb-1">Direction</div>
                    <select className="inp w-full" value={direction} onChange={(e) => setDirection(e.target.value)}>
                      <option value="long">Long only</option><option value="short">Short only (margin)</option><option value="both">Long and short (margin)</option></select></label>
                  <label><div className="lbl mb-1">Stop-loss</div>
                    <span className="flex gap-1"><select className="inp" value={risk.stop_type} onChange={(e) => setRisk({ ...risk, stop_type: e.target.value })}><option value="atr">× ATR</option><option value="pct">%</option></select>
                      <input className="inp w-16 num" type="number" step="0.1" value={risk.stop_value ?? ""} onChange={(e) => setRisk({ ...risk, stop_value: Number(e.target.value) })} /></span></label>
                  <label><div className="lbl mb-1">Take-profit (0 = none)</div>
                    <span className="flex gap-1"><select className="inp" value={risk.target_type} onChange={(e) => setRisk({ ...risk, target_type: e.target.value })}><option value="r">× risk (R)</option><option value="pct">%</option></select>
                      <input className="inp w-16 num" type="number" step="0.1" value={risk.target_value ?? ""} onChange={(e) => setRisk({ ...risk, target_value: Number(e.target.value) })} /></span></label>
                </div>
                <div className="grid grid-cols-5 gap-2">
                  {RISK_FIELDS.map(([k, l, h]) => <label key={k} title={h}><div className="lbl mb-1 truncate">{l}</div>
                    <input className="inp w-full num" type="number" step="0.1" value={risk[k] ?? ""} onChange={(e) => setRisk({ ...risk, [k]: Number(e.target.value) })} /></label>)}
                </div>
                {(interval === "15m" || interval === "30m") && (
                  <div className="text-warn text-[12.5px] border border-warn/30 px-2 py-1.5">
                    Short bars are noisy: stops sit close to the price and get hit by normal wobble, and fees add up over many trades.
                    1h or slower usually works better{symbols.some((x) => x.endsWith("-USD")) ? ", especially for crypto" : ""}.
                  </div>
                )}
                <label className="flex items-center gap-2 text-dim"><input type="checkbox" checked={!!risk.allow_manual_overlap} onChange={(e) => setRisk({ ...risk, allow_manual_overlap: e.target.checked })} />
                  Allow this algo to trade symbols I also hold or trade manually (they then share one position)</label>
              </fieldset>
              <div className="flex gap-2 items-center">
                <button className="btn !bg-acc/20 !border-acc/60" disabled={locked} onClick={save}>{editing ? "Save changes" : "Create algorithm"}</button>
                <Link className="btn" href={`/algo/backtest?strategy=${strategy}&symbol=${symbols[0] || "SPY"}`}>Backtest first</Link>
                {editing && <Link className="btn" href="/algo/builder" onClick={() => setTimeout(() => location.reload(), 50)}>+ New</Link>}
                {msg && <span className={msg.ok ? "text-up" : "text-down"}>{msg.t}</span>}
              </div>
            </div>)}
        </Panel>
        <div className="col-span-4 flex flex-col gap-2">
          <Panel title="How a trade happens">
            <ol className="p-3 text-[12.5px] text-dim space-y-1 list-decimal list-inside">
              <li>Each time a bar closes, the algo reads the latest real bars (only completed bars).</li>
              <li>The strategy produces a signal; each signal is recorded once and can never trade twice.</li>
              <li>Checks: market open, fresh price, FX rate, buying power, your portfolio risk limits, this algo's limits, and no clash with your manual trades.</li>
              <li>Size = risk per trade ÷ stop distance (converted to USD), capped by max order size.</li>
              <li>A market order with a protective stop (and target) goes to the same engine as your manual orders.</li>
              <li>It appears in Orders, Portfolio, the cash ledger and every analytics page, tagged with this algo's name.</li>
            </ol>
          </Panel>
          <Panel title="Your algorithms" bodyClass="overflow-auto max-h-[300px]">
            {!algos?.length ? <Empty>None yet.</Empty> : algos.map((a) => (
              <Link key={a.id} href={`/algo/builder?id=${a.id}`} className={`flex items-center justify-between px-3 py-1.5 border-b border-line hover:bg-panel2 ${a.id === editId ? "bg-navy/50" : ""}`}>
                <span>{a.name} <span className="text-faint text-[11.5px]">{a.strategy_name} · {a.interval}</span></span><StatusPill s={a.status} /></Link>))}
          </Panel>
        </div>
      </div>
    </div>
  );
}

export default function Page() { return <Suspense><Builder /></Suspense>; }
