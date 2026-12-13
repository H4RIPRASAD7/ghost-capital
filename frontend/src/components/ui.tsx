"use client";

import type { DataStatus, Quote } from "@/lib/types";
import { ago, chg, pct, px, tone, vol } from "@/lib/format";
import Link from "next/link";
import type { ReactNode } from "react";

export function StatusBadge({ status, source, asOf }: { status?: DataStatus | string; source?: string; asOf?: string | null }) {
  const s = status || "UNAVAILABLE";
  const cls = s === "LIVE" ? "text-up border-up/40" : s === "DELAYED" ? "text-warn border-warn/40" : "text-down border-down/40";
  const short = s === "LIVE" ? "LIVE" : s === "DELAYED" ? "DLY" : "N/A";
  return (
    <span title={`${s}${source ? ` · ${source}` : ""}${asOf ? ` · as of ${new Date(asOf).toLocaleString()} (${ago(asOf)})` : ""}`}
      className={`inline-block border px-1 text-[9.5px] leading-[14px] tracking-wider num ${cls}`}>{short}</span>
  );
}

export function Panel({ title, right, children, className = "", bodyClass = "" }:
  { title?: ReactNode; right?: ReactNode; children: ReactNode; className?: string; bodyClass?: string }) {
  return (
    <section className={`panel flex flex-col min-h-0 ${className}`}>
      {title !== undefined && <div className="panel-h"><span>{title}</span><span className="normal-case tracking-normal font-normal">{right}</span></div>}
      <div className={`min-h-0 flex-1 ${bodyClass}`}>{children}</div>
    </section>
  );
}

export function Stat({ label, value, sub, cls = "" }: { label: string; value: ReactNode; sub?: ReactNode; cls?: string }) {
  return (
    <div className="px-3 py-2 border-r border-line last:border-r-0 min-w-0">
      <div className="lbl truncate">{label}</div>
      <div className={`num text-[15px] mt-0.5 truncate ${cls}`}>{value}</div>
      {sub !== undefined && <div className="num text-[11px] text-dim truncate">{sub}</div>}
    </div>
  );
}

export function QuoteTable({ rows, names, compact = false, onRemove }:
  { rows: (Quote | undefined)[]; names?: Record<string, string>; compact?: boolean; onRemove?: (s: string) => void }) {
  return (
    <table className="tbl">
      <thead><tr>
        <th>Instrument</th><th>Last</th><th>Chg</th><th>Chg %</th>
        {!compact && <><th>High</th><th>Low</th><th>Prev Close</th><th>Volume</th></>}
        <th>Data</th>{onRemove && <th />}
      </tr></thead>
      <tbody>
        {rows.filter(Boolean).map((q) => {
          const r = q as Quote;
          return (
            <tr key={r.symbol}>
              <td>
                <Link href={`/terminal?symbol=${encodeURIComponent(r.symbol)}`} className="hover:text-acc">
                  <span className="num font-semibold">{r.symbol}</span>
                  <span className="text-dim ml-2 hidden xl:inline">{(names?.[r.symbol] || r.name || "").slice(0, 28)}</span>
                </Link>
              </td>
              <td className="num">{px(r.last)}</td>
              <td className={`num ${tone(r.change)}`}>{chg(r.change, r.last)}</td>
              <td className={`num ${tone(r.change_pct)}`}>{pct(r.change_pct)}</td>
              {!compact && <>
                <td className="num text-dim">{px(r.day_high)}</td>
                <td className="num text-dim">{px(r.day_low)}</td>
                <td className="num text-dim">{px(r.prev_close)}</td>
                <td className="num text-dim">{vol(r.volume)}</td>
              </>}
              <td><StatusBadge status={r.status} source={r.source} asOf={r.as_of} /></td>
              {onRemove && <td><button className="text-faint hover:text-down" onClick={() => onRemove(r.symbol)} title="Remove">✕</button></td>}
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

export function Planned({ phase, title, items, children }: { phase: number; title: string; items: string[]; children?: ReactNode }) {
  return (
    <div className="p-3 space-y-3">
      <Panel title={title} right={<span className="text-warn num">PHASE {phase} · NOT BUILT YET</span>}>
        <div className="p-4 text-dim leading-relaxed">
          <p className="mb-3 text-txt">This module is on the roadmap for Phase {phase}. Nothing on this page is mocked up: it will appear once it works against real data.</p>
          <ul className="grid grid-cols-2 gap-x-6 gap-y-1">{items.map((i) => <li key={i}>· {i}</li>)}</ul>
        </div>
      </Panel>
      {children}
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="p-6 text-center text-faint">{children}</div>;
}
