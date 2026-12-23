"use client";

import { useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { usePoll } from "@/lib/hooks";
import { cmoney, useDisplayCcy } from "@/lib/ccy";
import { ago, arrow, tone } from "@/lib/format";
import type { Summary } from "@/lib/types";
import type { AlgoT } from "@/components/Algo";
import { splitRecent, RECENT_HOURS } from "@/lib/recent";
import { CAREFUL, Hint, ROBOTS, SCard, localMoney, robotName, useNames } from "@/components/Simple";
import { MARKETS, SCANNER, SCAN_LIST_NAME, TESTED, playIcon, playName, playsFor, scannerFor, type MarketKey } from "@/lib/playbook";
import ReportCard from "@/components/ReportCard";
import ScanReportCard from "@/components/ScanReportCard";
import Icon, { IconTile } from "@/components/Icon";

type Sig = { id: number; algo: string | null; symbol: string; action: string; price: number | null; status: string; reason: string | null; time: string };

export default function Robots() {
  const { data: algos, reload } = usePoll<AlgoT[]>("/api/algo/algos", 15000);
  const { data: sigs } = usePoll<Sig[]>("/api/algo/signals?limit=300", 20000);
  const { data: s } = usePoll<Summary>("/api/account/summary", 30000);
  const names = useNames();
  const [ccy] = useDisplayCcy();
  const [creating, setCreating] = useState(false);
  const [showArchive, setShowArchive] = useState(false);
  const [showStopped, setShowStopped] = useState(false);
  // "Inactive" = switched off and holding nothing. Those are tucked away; anything running, paused or still holding shows.
  const isActive = (a: AlgoT) => a.status !== "STOPPED" || a.open_positions > 0;
  const active = algos?.filter(isActive) || [];
  const inactive = algos?.filter((a) => !isActive(a)) || [];
  const { recent, archive } = splitRecent(sigs, (g) => g.time);
  const m = (v: number | null | undefined, sign = false) => cmoney(v, ccy, s?.fx, sign);

  return (
    <div className="space-y-5">
      <SCard>
        <div className="flex items-start gap-4">
          <IconTile name="bot" size={26} />
          <div className="flex-1">
            <h1 className="text-[20px] font-semibold">Robots</h1>
            <Hint>A robot watches a list of companies for you. When its rule says "now", it buys, and it always sets a safety net that sells automatically if the price drops too far. It uses the same practice money as you, and everything it does shows up on your Home page.</Hint>
          </div>
          {!creating && <button className="s-btn s-pri" onClick={() => setCreating(true)}><Icon name="plus" size={15} className="mr-1 -mt-0.5" />New robot</button>}
        </div>
      </SCard>

      {creating && <NewRobot onClose={() => setCreating(false)} onDone={() => { setCreating(false); reload(); }} />}

      {active.map((a) => <RobotCard key={a.id} a={a} m={m} onDone={reload} />)}
      {algos && !active.length && !creating && <SCard><Hint>{inactive.length ? "No robots are switched on right now." : "You haven't made any robots yet."} Press <b><Icon name="plus" size={15} className="mr-1 -mt-0.5" />New robot</b> to pick one.</Hint></SCard>}
      {inactive.length > 0 && (
        <div>
          <button className="text-acc text-[13px]" onClick={() => setShowStopped(!showStopped)}>
            {showStopped ? "▾ Hide robot archive" : `▸ Robot archive (${inactive.length} switched off)`}
          </button>
          {showStopped && <div className="mt-3 space-y-5 opacity-75">
            <Hint>Robots you turned off that hold nothing. Their full history is kept, and you can turn any of them back on.</Hint>{inactive.map((a) => <RobotCard key={a.id} a={a} m={m} onDone={reload} />)}</div>}
        </div>
      )}

      <SCard title="What the robots have been doing" right={<span className="text-faint text-[12px]">last {RECENT_HOURS} hours</span>}>
        {!recent.length && <Hint>{sigs?.length ? `Nothing in the last ${RECENT_HOURS} hours. Older activity is in the archive below.` : "Nothing yet. Robots only act when a market is open and their rule is triggered, so it can take a while."}</Hint>}
        <SignalList items={recent} names={names} />
        {archive.length > 0 && (
          <div className="mt-3 border-t border-line pt-3">
            <button className="text-acc text-[13px]" onClick={() => setShowArchive(!showArchive)}>
              {showArchive ? "▾ Hide archive" : `▸ Archive (${archive.length} older ${archive.length === 1 ? "item" : "items"})`}
            </button>
            {showArchive && <div className="mt-2 opacity-80"><SignalList items={archive} names={names} withDate /></div>}
          </div>
        )}
      </SCard>
      <p className="text-faint text-[12px]">Want all the details? The <Link href="/algo/overview" className="text-acc">Pro robot pages</Link> show every signal, log and backtest.</p>
    </div>
  );
}

function SignalList({ items, names, withDate = false }: { items: Sig[]; names: Record<string, string>; withDate?: boolean }) {
  return (
    <div className="divide-y divide-line">
      {items.map((g) => (
        <div key={g.id} className="flex items-center gap-3 py-2.5">
          <SigIcon g={g} />
          <span className="flex-1">{sentence(g, names[g.symbol] || g.symbol)}</span>
          <span className="text-faint text-[12px]">{g.algo} · {withDate ? new Date(g.time).toLocaleString("en-GB", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }) : ago(g.time)}</span>
        </div>
      ))}
    </div>
  );
}

function sentence(g: Sig, name: string) {
  const verb = g.action === "ENTER_LONG" ? "buy" : g.action === "EXIT_LONG" ? "sell" : g.action === "ENTER_SHORT" ? "bet against" : "close its bet against";
  const did = g.action === "ENTER_LONG" ? "Bought" : g.action === "EXIT_LONG" ? "Sold" : g.action === "ENTER_SHORT" ? "Bet against" : "Closed the bet against";
  if (g.status === "EXECUTED") return <>{did} {name}{g.price ? <span className="text-dim"> (price around {localMoney(g.price, g.symbol.endsWith(".L") ? "GBp" : g.symbol.endsWith(".NS") ? "INR" : "USD")})</span> : null}</>;
  if (g.status === "PENDING") return <>Getting ready to {verb} {name}</>;
  return <>Wanted to {verb} {name} but didn't: <span className="text-dim">{plainSkip(g.reason)}</span></>;
}

function plainSkip(r: string | null): string {
  if (!r) return "no reason given";
  if (r.includes("market closed")) return "the market was closed";
  if (r.includes("max positions")) return "it already holds as many companies as it's allowed";
  if (r.includes("not enough free cash")) return "there wasn't enough spare cash left";
  if (r.includes("waiting for fresh data") || r.includes("older than")) return "the price feed was running late";
  if (r.includes("manual")) return "you already own it yourself, so the robot leaves it alone";
  if (r.includes("still working")) return "it's still waiting on an earlier order";
  if (r.includes("another algorithm")) return "another robot already owns it";
  if (r.includes("portfolio risk")) return "your overall safety limits would be broken";
  if (r.includes("rounds to zero")) return "the amount it's allowed to spend is less than one share";
  if (r.includes("buying power")) return "not enough cash";
  return r;
}

function RobotCard({ a, m, onDone }: { a: AlgoT; m: (v: number | null | undefined, sign?: boolean) => string; onDone: () => void }) {
  const [busy, setBusy] = useState(false);
  const [askStop, setAskStop] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const act = async (path: string, body?: object) => {
    setBusy(true); setErr(null);
    try { await api(`/api/algo/algos/${a.id}/${path}`, { method: "POST", body }); } catch (e: any) { setErr(e.message); }
    setBusy(false); setAskStop(false); onDone();
  };
  const robot = ROBOTS.find((r) => r.key === a.strategy);
  const isScan = a.strategy === "scanner";
  const label = isScan ? `${SCANNER.name} · ${SCAN_LIST_NAME[String((a.params as Record<string, unknown>)?.market ?? "")] || ""} · holds the top ${a.params?.top_n}`
    : playName(a.strategy, a.params) || robotName(a.strategy);
  const every = a.interval === "1d" ? "checks once a day" : a.interval === "1h" ? "checks every hour" : `checks every ${a.interval}`;
  const profit = a.realized_pnl + (a.unrealized_pnl || 0);
  const careful = isScan ? undefined : CAREFUL.find((c) => c.risk === a.risk?.risk_per_trade_pct)?.label;
  return (
    <SCard>
      <div className="flex items-start gap-4">
        <IconTile name={playIcon(a.strategy, a.params) || robot?.icon || "bot"} size={22} tone={a.status === "RUNNING" ? "acc" : "dim"} />
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-3">
            <span className="text-[17px] font-semibold truncate min-w-0" title={a.name}>{a.name}</span>
            <span className={`shrink-0 text-[12.5px] rounded-full px-2 py-0.5 border ${a.status === "RUNNING" ? "text-up border-up/40" : a.status === "PAUSED" ? "text-warn border-warn/40" : "text-dim border-line2"}`}>
              {a.status === "RUNNING" ? "● Working" : a.status === "PAUSED" ? "Paused" : a.open_positions > 0 ? "Off · winding down" : "Off"}
            </span>
          </div>
          <div className="text-dim text-[13px] mt-1">{label}{careful ? ` · ${careful}` : ""} · {isScan ? `scans ${a.symbols.length - 1} companies` : `watching ${a.symbols.length}`} · {every}</div>
          {a.status_reason && a.status !== "RUNNING" && <div className="text-warn text-[12.5px] mt-1">{a.status_reason}</div>}
          <div className="flex gap-8 mt-3">
            <div><div className="text-faint text-[12px]">Holding now</div><div className="num text-[16px]">{a.open_positions}</div></div>
            <div><div className="text-faint text-[12px]">Finished trades</div><div className="num text-[16px]">{a.closed_trades}</div></div>
            <div><div className="text-faint text-[12px]">Profit so far</div><div className={`num text-[16px] ${tone(profit)}`}>{arrow(profit)}{m(Math.abs(profit))}</div></div>
            <div><div className="text-faint text-[12px]">Last check</div><div className="text-[14px]">{a.last_tick_at ? ago(a.last_tick_at) : "not yet"}</div></div>
          </div>
          {a.budget_usd ? (
            <div className="mt-3 max-w-[420px]">
              <div className="flex justify-between text-[12px] text-faint"><span>Budget used</span>
                <span className="num">{m(a.invested_usd)} of {m(a.budget_usd)} ({a.risk?.budget_pct}% of your money)</span></div>
              <div className="h-1.5 rounded-full bg-line mt-1 overflow-hidden">
                <div className="h-full bg-acc rounded-full" style={{ width: `${Math.min(100, (a.invested_usd / a.budget_usd) * 100)}%` }} />
              </div>
            </div>
          ) : null}
        </div>
        <div className="flex flex-col gap-2 w-[170px]">
          {a.status === "STOPPED" && <button disabled={busy} className="s-btn s-buy" onClick={() => act("start")}><Icon name="play" size={14} className="mr-1.5 -mt-0.5" />Turn on</button>}
          {a.status === "RUNNING" && <button disabled={busy} className="s-btn" onClick={() => act("pause")}><Icon name="pause" size={14} className="mr-1.5 -mt-0.5" />Pause</button>}
          {a.status === "PAUSED" && <button disabled={busy} className="s-btn s-buy" onClick={() => act("resume")}><Icon name="play" size={14} className="mr-1.5 -mt-0.5" />Resume</button>}
          {a.status === "RUNNING" && <button disabled={busy} className="s-btn" onClick={() => act("run-now")}><Icon name="refresh" size={14} className="mr-1.5 -mt-0.5" />Check now</button>}
          {a.status !== "STOPPED" && !askStop && <button disabled={busy} className="s-btn" onClick={() => setAskStop(true)}><Icon name="stop" size={14} className="mr-1.5 -mt-0.5" />Turn off</button>}
        </div>
      </div>
      {askStop && (
        <div className="mt-4 rounded-lg border border-line2 p-3">
          <div className="text-[13.5px] mb-2">Turn off {a.name}. What about the things it bought ({a.open_positions})?</div>
          <div className="flex gap-2">
            <button disabled={busy} className="s-btn" onClick={() => act("stop", { cancel_orders: true, flatten: false })}>Keep them</button>
            <button disabled={busy} className="s-btn s-sell" onClick={() => act("stop", { cancel_orders: true, flatten: true })}>Sell them now</button>
            <button className="s-btn ml-auto" onClick={() => setAskStop(false)}>Never mind</button>
          </div>
          <div className="text-faint text-[12px] mt-2">If you keep them, its safety nets are cancelled, so they become yours to manage.</div>
        </div>
      )}
      {err && <div className="text-down mt-2">{err}</div>}
    </SCard>
  );
}

function NewRobot({ onClose, onDone }: { onClose: () => void; onDone: () => void }) {
  const [market, setMarket] = useState<MarketKey>("us");
  const plays = playsFor(market);
  const [pick, setPick] = useState<string>("");
  const [care, setCare] = useState("normal");
  const [share, setShare] = useState(25);
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const mk = MARKETS.find((m) => m.key === market)!;
  const scan = scannerFor(market);
  const isScan = !!scan && pick === scan.id;
  const play = isScan ? null : plays.find((p) => p.id === pick) || plays[0];
  const chosenName = isScan ? `${mk.short} ${SCANNER.name}` : play ? `${mk.short} ${play.name}` : "";
  const c = CAREFUL.find((x) => x.key === care)!;

  const create = async () => {
    if (!play && !isScan) return;
    setBusy(true); setErr(null);
    try {
      const a = isScan ? await api<AlgoT>("/api/algo/algos", { method: "POST", body: {
        name: name.trim() || chosenName, strategy: "scanner", params: { ...scan!.params, market }, symbols: [],
        interval: "1d", direction: "long", risk: { budget_pct: share } } })
      : await api<AlgoT>("/api/algo/algos", { method: "POST", body: {
        name: name.trim() || chosenName, strategy: play!.strategy, params: play!.params, symbols: mk.symbols,
        interval: "1d", direction: "long",
        risk: { risk_per_trade_pct: c.risk, max_positions: Math.min(c.maxPos, mk.symbols.length),
                // spread the budget over the positions it can hold, never more per order than the careful level allows
                max_order_pct: Math.max(1, Math.min(c.maxOrder, Math.round((share / Math.min(c.maxPos, mk.symbols.length)) * 10) / 10)),
                budget_pct: share, stop_type: "atr", stop_value: play!.stop, target_value: 0 } } });
      await api(`/api/algo/algos/${a.id}/start`, { method: "POST" });
      onDone();
    } catch (e: any) { setErr(e.message); setBusy(false); }
  };

  return (
    <SCard title="New robot" right={<button className="text-dim hover:text-txt" onClick={onClose}>✕ Close</button>}>
      <div className="space-y-5">
        <div>
          <div className="text-[14px] font-medium mb-2">1. Which market?</div>
          <div className="grid grid-cols-4 gap-2">
            {MARKETS.map((m) => (
              <button key={m.key} className="s-pick text-center" data-on={market === m.key} onClick={() => { setMarket(m.key); setPick(""); }}>
                <div className="font-semibold">{m.label}</div><div className="text-faint text-[12px]">{m.symbols.length} {m.key === "crypto" ? "coins" : "stocks and funds"}</div>
              </button>
            ))}
          </div>
          <div className="text-dim text-[12.5px] mt-2">{mk.note}</div>
        </div>
        <div>
          <div className="text-[14px] font-medium mb-1">2. Pick a strategy</div>
          <div className="text-faint text-[12px] mb-2">Ranked by backtest on real daily prices: picked on {TESTED.pick}, then checked on {TESTED.check}, with all fees and taxes. Past results don't guarantee future ones.</div>
          {scan && (
            <button className="s-pick w-full mb-3" data-on={isScan} onClick={() => setPick(scan.id)}>
              <div className="flex items-center gap-2">
                <span className="font-semibold text-[14.5px] flex items-center gap-2"><Icon name={SCANNER.icon} size={17} className="text-acc" />{SCANNER.name}</span>
                <span className="text-[11px] rounded-full px-2 py-0.5 border border-acc/40 text-acc">New · scans the whole {SCAN_LIST_NAME[market]}</span>
              </div>
              <div className="text-[13px] mt-1">{SCANNER.what(scan.params.top_n, scan.stats.listSize)}</div>
              <div className="text-dim text-[12px] mt-1">{SCANNER.why}</div>
              <ScanReportCard s={scan.stats} listName={SCAN_LIST_NAME[market]} />
            </button>
          )}
          {!plays.length ? <Hint>No strategies tested for this market yet.</Hint> : (
            <div className="grid grid-cols-2 gap-3">
              {plays.map((p) => (
                <button key={p.id} className="s-pick" data-on={!isScan && play?.id === p.id} onClick={() => setPick(p.id)}>
                  <div className="flex items-center gap-2">
                    <span className="font-semibold text-[14.5px] flex items-center gap-2"><Icon name={p.icon} size={17} className="text-acc" />{p.name}</span>
                    <span className="ml-auto text-[11px] rounded-full px-2 py-0.5 border border-line2 text-dim">#{p.stats.rank}</span>
                  </div>
                  <div className="text-[13px] mt-1">{p.what}</div>
                  <div className="text-dim text-[12px] mt-1">{p.why}</div>
                  <ReportCard s={p.stats} />
                </button>
              ))}
            </div>
          )}
        </div>
        <div>
          <div className="text-[14px] font-medium mb-2">3. How careful should it be?</div>
          {isScan ? <Hint>Not needed for the scanner: it splits its budget equally across its top {scan!.params.top_n} and puts a safety net 20% under each one.</Hint> : (
          <div className="grid grid-cols-3 gap-3">
            {CAREFUL.map((x) => (
              <button key={x.key} className="s-pick" data-on={care === x.key} onClick={() => setCare(x.key)}>
                <div className="font-semibold">{x.label}</div><div className="text-dim text-[12.5px] mt-1">{x.text}</div>
              </button>
            ))}
          </div>)}
        </div>
        <div>
          <div className="text-[14px] font-medium mb-1">4. How much of your money can it use?</div>
          <div className="text-faint text-[12px] mb-2">Its budget. It never has more than this invested at once, so several robots can share your account fairly.</div>
          <div className="grid grid-cols-4 gap-3">
            {[10, 25, 40, 100].map((v) => (
              <button key={v} className="s-pick text-center" data-on={share === v} onClick={() => setShare(v)}>
                <div className="font-semibold">{v === 100 ? "All of it" : `${v}%`}</div>
              </button>
            ))}
          </div>
        </div>
        <div>
          <div className="text-[14px] font-medium mb-2">5. Give it a name (optional)</div>
          <input className="s-inp w-[320px]" placeholder={chosenName} value={name} onChange={(e) => setName(e.target.value)} maxLength={60} />
        </div>
        {isScan && (
          <div className="rounded-lg bg-panel2 p-3 text-[13px] text-dim">
            Every trading day at the open, <b className="text-txt">{name.trim() || chosenName}</b> ranks all {scan!.stats.listSize} companies
            in the {SCAN_LIST_NAME[market]} on yesterday's close. On the first trading day of each month (and straight away when you
            create it) it buys the top {scan!.params.top_n} that are in an uptrend, each getting an equal slice of its {share}% budget.
            Any day, it sells a company that falls below its 200-day average{scan!.params.regime ? ", and everything if the whole market drops below its 200-day average" : ""}.
            It skips companies you or another robot already own, and pauses itself if it loses more than 2% of your money in a day.
          </div>
        )}
        {play && (
          <div className="rounded-lg bg-panel2 p-3 text-[13px] text-dim">
            Once a day, after each close, <b className="text-txt">{name.trim() || `${mk.short} ${play.name}`}</b> checks {mk.symbols.length} {market === "crypto" ? "coins" : "stocks and funds"}.
            When its rule fires it buys at the next open, risking about {c.risk}% of your money on that trade, with a wide safety net ({play.stop}× the normal daily move) underneath.
            It holds up to {Math.min(c.maxPos, mk.symbols.length)} at once, never has more than {share}% of your money invested, and pauses itself if it loses more than 2% of your money in a day.
          </div>
        )}
        {err && <div className="text-down">{err}</div>}
        <div className="flex gap-2">
          <button disabled={busy || (!play && !isScan)} className="s-btn s-buy" onClick={create}>{busy ? "Starting…" : <><Icon name="play" size={14} className="mr-1.5 -mt-0.5" />Create and turn on</>}</button>
          <button className="s-btn" onClick={onClose}>Cancel</button>
        </div>
      </div>
    </SCard>
  );
}


function SigIcon({ g }: { g: Sig }) {
  if (g.status === "EXECUTED") return g.action.startsWith("ENTER") ? <IconTile name="arrowUp" size={14} tone="up" /> : <IconTile name="arrowDown" size={14} tone="down" />;
  if (g.status === "REJECTED") return <IconTile name="alert" size={14} tone="down" />;
  if (g.status === "PENDING") return <IconTile name="clock" size={14} tone="dim" />;
  return <IconTile name="thought" size={14} tone="dim" />;
}
