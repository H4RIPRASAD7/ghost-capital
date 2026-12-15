"use client";

import { useState } from "react";
import { usePoll } from "@/lib/hooks";
import { RECENT_HOURS, splitRecent } from "@/lib/recent";
import { dt } from "@/lib/format";
import type { AlgoT } from "@/components/Algo";
import { Empty, Panel } from "@/components/ui";

export default function Signals() {
  const { data: algos } = usePoll<AlgoT[]>("/api/algo/algos", 0);
  const [aid, setAid] = useState("");
  const [status, setStatus] = useState("");
  const { data } = usePoll<any[]>(`/api/algo/signals?limit=500${aid ? `&algo_id=${aid}` : ""}`, 10000);
  const [view, setView] = useState("recent");
  const parts = splitRecent(data, (s) => s.time);
  const rows = (view === "recent" ? parts.recent : parts.archive).filter((s) => !status || s.status === status);
  return (
    <div className="p-2">
      <Panel title={view === "recent" ? `Trading signals (last ${RECENT_HOURS} hours)` : "Trading signals archive"} bodyClass="overflow-auto" right={<span className="flex gap-2">
        <select className="inp !py-0" value={view} onChange={(e) => setView(e.target.value)}><option value="recent">Last {RECENT_HOURS} hours</option><option value="archive">Archive (older)</option></select>
        <select className="inp !py-0" value={aid} onChange={(e) => setAid(e.target.value)}><option value="">All algorithms</option>{algos?.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}</select>
        <select className="inp !py-0" value={status} onChange={(e) => setStatus(e.target.value)}><option value="">All outcomes</option><option>EXECUTED</option><option>SKIPPED</option><option>REJECTED</option></select></span>}>
        {!data ? <Empty>Loading…</Empty> : !rows.length ? <Empty>{view === "recent" && parts.archive.length ? `Nothing in the last ${RECENT_HOURS} hours. ${parts.archive.length} older signals are in the archive.` : "No signals yet. Running algorithms record one here every time a closed bar triggers their entry or exit rules."}</Empty> : (
          <table className="tbl"><thead><tr><th>Recorded</th><th>Algorithm</th><th>Symbol</th><th>Signal</th><th>Bar close</th><th>Price</th><th>Outcome</th><th className="!text-left">Detail</th><th>Order</th></tr></thead>
            <tbody>{rows.map((s) => (
              <tr key={s.id}>
                <td className="num text-dim">{dt(s.time)}</td><td>{s.algo}</td><td className="num font-semibold">{s.symbol}</td>
                <td className={`num ${s.action.startsWith("ENTER_LONG") ? "text-up" : s.action.startsWith("ENTER_SHORT") ? "text-down" : "text-warn"}`}>{s.action.replace("_", " ")}</td>
                <td className="num text-faint">{new Date(s.bar_time * 1000).toLocaleString()}</td><td className="num">{s.price?.toFixed(4)}</td>
                <td className={s.status === "EXECUTED" ? "text-up" : s.status === "REJECTED" ? "text-down" : "text-dim"}>{s.status}</td>
                <td className="!text-left text-[11px] text-dim max-w-[420px] truncate" title={s.reason || JSON.stringify(s.details)}>
                  {s.reason || (s.details?.qty ? `qty ${s.details.qty}, stop ${s.details.stop}${s.details.target ? `, target ${s.details.target}` : ""}, risk $${s.details.risk_usd}` : "")}</td>
                <td className="num">{s.order_id ? `#${s.order_id}` : "—"}</td>
              </tr>))}</tbody></table>)}
      </Panel>
    </div>
  );
}
