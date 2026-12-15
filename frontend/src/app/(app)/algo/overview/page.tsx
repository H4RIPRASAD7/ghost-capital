"use client";

import { useState } from "react";

import Link from "next/link";
import { usePoll } from "@/lib/hooks";
import { ago, dt, money, tone } from "@/lib/format";
import { AlgoControls, type AlgoT, KillSwitch, LiveBanner, StatusPill } from "@/components/Algo";
import { Empty, Panel, Stat } from "@/components/ui";

export default function Overview() {
  const { data: algos, reload } = usePoll<AlgoT[]>("/api/algo/algos", 10000);
  const { data: sigs } = usePoll<any[]>("/api/algo/signals?limit=12", 10000);
  const { data: logs } = usePoll<any[]>("/api/algo/logs?limit=12", 10000);
  const running = algos?.filter((a) => a.status === "RUNNING").length ?? 0;
  const [view, setView] = useState<"active" | "archive">("active");
  const isActive = (a: AlgoT) => a.status !== "STOPPED" || a.open_positions > 0; // archive = stopped and flat
  const shown = (algos || []).filter((a) => (view === "active" ? isActive(a) : !isActive(a)));
  const archived = (algos || []).filter((a) => !isActive(a)).length;
  const realized = algos?.reduce((s, a) => s + (a.realized_pnl || 0), 0) ?? 0;
  const unreal = algos?.reduce((s, a) => s + (a.unrealized_pnl || 0), 0) ?? 0;
  return (
    <div className="p-2 space-y-2">
      <LiveBanner />
      <Panel title="Algorithmic trading" right={<span className="flex gap-2 items-center"><Link href="/algo/builder" className="btn !py-0.5">+ New algorithm</Link><KillSwitch onDone={reload} /></span>}>
        <div className="grid grid-cols-6">
          <Stat label="Algorithms" value={algos?.length ?? "—"} />
          <Stat label="Running" value={running} cls={running ? "text-up" : ""} />
          <Stat label="Open algo positions" value={algos?.reduce((s, a) => s + a.open_positions, 0) ?? "—"} />
          <Stat label="Signals (24h)" value={algos?.reduce((s, a) => s + a.signals_24h, 0) ?? "—"} />
          <Stat label="Realised P&L (algos)" value={money(realized, true)} cls={tone(realized)} />
          <Stat label="Unrealised P&L (algos)" value={money(unreal, true)} cls={tone(unreal)} />
        </div>
      </Panel>
      <Panel title={view === "active" ? "Algorithms" : "Algorithm archive (stopped, holding nothing)"} bodyClass="overflow-auto" right={
        <select className="inp !py-0" value={view} onChange={(e) => setView(e.target.value as "active" | "archive")}>
          <option value="active">Active</option><option value="archive">Archive ({archived})</option></select>}>
        {!algos ? <Empty>Loading…</Empty> : !shown.length ? <Empty>{view === "archive" ? "Nothing archived. Stopped algorithms with no open positions move here." : <>No active algorithms. <Link className="text-acc" href="/algo/library">Pick a strategy</Link> to create one{archived ? `, or restart one from the archive (${archived})` : ""}.</>}</Empty> : (
          <table className="tbl"><thead><tr><th>Name</th><th>Status</th><th>Strategy</th><th>Instruments</th><th>Bars</th><th>Dir</th><th>Open</th><th>Trades</th><th>Realised</th><th>Unrealised</th><th>Last check</th><th className="!text-left">Controls</th></tr></thead>
            <tbody>{shown.map((a) => (
              <tr key={a.id}>
                <td><Link className="hover:text-acc font-semibold" href={`/algo/builder?id=${a.id}`}>{a.name}</Link></td>
                <td title={a.status_reason || ""}><StatusPill s={a.status} /></td>
                <td className="text-dim">{a.strategy_name}</td>
                <td className="num text-[11.5px] max-w-[220px] truncate" title={a.symbols.join(", ")}>{a.symbols.join(", ")}</td>
                <td className="num">{a.interval}</td><td>{a.direction}</td><td className="num">{a.open_positions}</td><td className="num">{a.closed_trades}</td>
                <td className={`num ${tone(a.realized_pnl)}`}>{money(a.realized_pnl, true)}</td>
                <td className={`num ${tone(a.unrealized_pnl)}`}>{money(a.unrealized_pnl, true)}</td>
                <td className="num text-faint">{a.last_tick_at ? ago(a.last_tick_at) : "—"}</td>
                <td className="!text-left"><AlgoControls a={a} onDone={reload} compact /></td>
              </tr>))}</tbody></table>)}
      </Panel>
      <div className="grid grid-cols-2 gap-2">
        <Panel title="Latest signals" right={<Link className="text-acc" href="/algo/signals">All →</Link>} bodyClass="overflow-auto">
          {!sigs?.length ? <Empty>No signals yet.</Empty> : (
            <table className="tbl"><thead><tr><th>Time</th><th>Algo</th><th>Signal</th><th>Status</th></tr></thead>
              <tbody>{sigs.map((s) => <tr key={s.id}><td className="num text-dim">{dt(s.time)}</td><td>{s.algo}</td>
                <td className="num">{s.action.replace("_", " ")} {s.symbol}</td>
                <td className={s.status === "EXECUTED" ? "text-up" : s.status === "REJECTED" ? "text-down" : "text-dim"} title={s.reason || ""}>{s.status}{s.reason ? ` · ${s.reason.slice(0, 40)}` : ""}</td></tr>)}</tbody></table>)}
        </Panel>
        <Panel title="Latest activity" right={<Link className="text-acc" href="/algo/logs">Logs →</Link>} bodyClass="overflow-auto">
          {!logs?.length ? <Empty>No activity yet.</Empty> : logs.map((l) => (
            <div key={l.id} className="px-3 py-1 border-b border-line text-[12px]"><span className="num text-faint mr-2">{dt(l.time)}</span>
              <span className={l.level === "error" ? "text-down" : l.level === "warn" ? "text-warn" : "text-dim"}>{l.event}</span>
              <span className="ml-2">{l.algo ? `${l.algo}: ` : ""}{l.message}</span></div>))}
        </Panel>
      </div>
    </div>
  );
}
