"use client";

import { useState } from "react";
import { usePoll } from "@/lib/hooks";
import { RECENT_HOURS, splitRecent } from "@/lib/recent";
import { dt } from "@/lib/format";
import type { AlgoT } from "@/components/Algo";
import { Empty, Panel } from "@/components/ui";

export default function Logs() {
  const { data: algos } = usePoll<AlgoT[]>("/api/algo/algos", 0);
  const [aid, setAid] = useState("");
  const [level, setLevel] = useState("");
  const { data } = usePoll<any[]>(`/api/algo/logs?limit=1000${aid ? `&algo_id=${aid}` : ""}${level ? `&level=${level}` : ""}`, 10000);
  const [view, setView] = useState("recent");
  const parts = splitRecent(data, (l) => l.time);
  const rows = view === "recent" ? parts.recent : parts.archive;
  const { data: runs } = usePoll<any[]>(aid ? `/api/algo/runs?algo_id=${aid}` : null, 0);
  return (
    <div className="p-2 grid grid-cols-12 gap-2">
      <Panel className={aid ? "col-span-9" : "col-span-12"} title={view === "recent" ? `Execution log (last ${RECENT_HOURS} hours)` : "Execution log archive (permanent, append-only)"} bodyClass="overflow-auto max-h-[calc(100vh-130px)]" right={<span className="flex gap-2">
        <select className="inp !py-0" value={view} onChange={(e) => setView(e.target.value)}><option value="recent">Last {RECENT_HOURS} hours</option><option value="archive">Archive (older)</option></select>
        <select className="inp !py-0" value={aid} onChange={(e) => setAid(e.target.value)}><option value="">All algorithms</option>{algos?.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}</select>
        <select className="inp !py-0" value={level} onChange={(e) => setLevel(e.target.value)}><option value="">All levels</option><option value="info">info</option><option value="warn">warn</option><option value="error">error</option></select></span>}>
        {!data ? <Empty>Loading…</Empty> : !rows.length ? <Empty>{view === "recent" && parts.archive.length ? `Nothing in the last ${RECENT_HOURS} hours. Older entries (${parts.archive.length}) are in the archive.` : "Nothing logged yet."}</Empty> : (
          <table className="tbl"><thead><tr><th>Time</th><th>Algorithm</th><th>Level</th><th>Event</th><th>Symbol</th><th className="!text-left">Message</th></tr></thead>
            <tbody>{rows.map((l) => <tr key={l.id}><td className="num text-dim">{dt(l.time)}</td><td>{l.algo || "—"}</td>
              <td className={l.level === "error" ? "text-down" : l.level === "warn" ? "text-warn" : "text-dim"}>{l.level}</td><td className="num text-[11.5px]">{l.event}</td>
              <td className="num">{l.symbol || ""}</td><td className="!text-left !whitespace-normal" title={JSON.stringify(l.data)}>{l.message}</td></tr>)}</tbody></table>)}
      </Panel>
      {aid && <Panel className="col-span-3" title="Run history">
        {!runs?.length ? <Empty>Never started.</Empty> : (
          <table className="tbl"><thead><tr><th>Started</th><th>Ended</th></tr></thead>
            <tbody>{runs.map((r) => <tr key={r.id} title={r.end_reason || ""}><td className="num">{dt(r.started_at)}</td><td className="num">{r.ended_at ? dt(r.ended_at) : <span className="text-up">running</span>}</td></tr>)}</tbody></table>)}
      </Panel>}
    </div>
  );
}
