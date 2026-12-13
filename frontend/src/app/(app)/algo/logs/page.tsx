"use client";

import { useState } from "react";
import { usePoll } from "@/lib/hooks";
import { dt } from "@/lib/format";
import type { AlgoT } from "@/components/Algo";
import { Empty, Panel } from "@/components/ui";

export default function Logs() {
  const { data: algos } = usePoll<AlgoT[]>("/api/algo/algos", 0);
  const [aid, setAid] = useState("");
  const [level, setLevel] = useState("");
  const { data } = usePoll<any[]>(`/api/algo/logs?limit=1000${aid ? `&algo_id=${aid}` : ""}${level ? `&level=${level}` : ""}`, 10000);
  const { data: runs } = usePoll<any[]>(aid ? `/api/algo/runs?algo_id=${aid}` : null, 0);
  return (
    <div className="p-2 grid grid-cols-12 gap-2">
      <Panel className={aid ? "col-span-9" : "col-span-12"} title="Execution log (permanent, append-only)" bodyClass="overflow-auto max-h-[calc(100vh-130px)]" right={<span className="flex gap-2">
        <select className="inp !py-0" value={aid} onChange={(e) => setAid(e.target.value)}><option value="">All algorithms</option>{algos?.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}</select>
        <select className="inp !py-0" value={level} onChange={(e) => setLevel(e.target.value)}><option value="">All levels</option><option value="info">info</option><option value="warn">warn</option><option value="error">error</option></select></span>}>
        {!data ? <Empty>Loading…</Empty> : !data.length ? <Empty>Nothing logged yet.</Empty> : (
          <table className="tbl"><thead><tr><th>Time</th><th>Algorithm</th><th>Level</th><th>Event</th><th>Symbol</th><th className="!text-left">Message</th></tr></thead>
            <tbody>{data.map((l) => <tr key={l.id}><td className="num text-dim">{dt(l.time)}</td><td>{l.algo || "—"}</td>
              <td className={l.level === "error" ? "text-down" : l.level === "warn" ? "text-warn" : "text-dim"}>{l.level}</td><td className="num text-[10.5px]">{l.event}</td>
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
