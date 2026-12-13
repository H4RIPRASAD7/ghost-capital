"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { usePoll, useQuotes } from "@/lib/hooks";
import type { Instrument } from "@/lib/types";
import { Empty, Panel, QuoteTable } from "@/components/ui";

type WL = { id: number; name: string; items: { symbol: string; name: string; asset_class: string; tradable: boolean }[] };

export default function Watchlist() {
  const { data: lists, reload } = usePoll<WL[]>("/api/watchlists", 0);
  const [active, setActive] = useState<number | null>(null);
  const [add, setAdd] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  useEffect(() => { if (lists?.length && (active === null || !lists.find((l) => l.id === active))) setActive(lists[0].id); }, [lists, active]);
  const wl = lists?.find((l) => l.id === active);
  const syms = wl?.items.map((i) => i.symbol) || [];
  const quotes = useQuotes(syms);
  const names = Object.fromEntries((wl?.items || []).map((i) => [i.symbol, i.name]));

  const addSymbol = async () => {
    if (!wl || !add) return;
    setMsg(null);
    const s = add.trim().toUpperCase();
    try {
      const found = await api<Instrument[]>(`/api/market/instruments?q=${encodeURIComponent(s)}`);
      if (!found.find((i) => i.symbol === s)) await api("/api/market/instruments/resolve", { method: "POST", body: { symbol: s } });
      await api(`/api/watchlists/${wl.id}/items`, { method: "POST", body: { symbol: s } });
      setAdd(""); reload();
    } catch (e: any) { setMsg(e.message); }
  };
  const remove = async (s: string) => { if (wl) { await api(`/api/watchlists/${wl.id}/items/${encodeURIComponent(s)}`, { method: "DELETE" }); reload(); } };
  const newList = async () => { const n = prompt("Watchlist name"); if (n) { const w = await api<WL>("/api/watchlists", { method: "POST", body: { name: n } }); setActive(w.id); reload(); } };
  const delList = async () => { if (wl && confirm(`Delete watchlist "${wl.name}"?`)) { await api(`/api/watchlists/${wl.id}`, { method: "DELETE" }); setActive(null); reload(); } };

  return (
    <div className="p-2">
      <Panel title={
        <span className="flex -my-1.5">{lists?.map((l) => <button key={l.id} className="tab" data-on={l.id === active} onClick={() => setActive(l.id)}>{l.name}</button>)}
          <button className="tab" onClick={newList}>+ New</button></span>}
        right={<span className="flex items-center gap-2">
          <input className="inp !py-0.5 w-40 num uppercase" placeholder="Add symbol" value={add} onChange={(e) => setAdd(e.target.value)} onKeyDown={(e) => e.key === "Enter" && addSymbol()} />
          <button className="btn !py-0.5" onClick={addSymbol}>Add</button>
          {wl && <button className="text-faint hover:text-down" onClick={delList}>Delete list</button>}
        </span>}>
        {msg && <div className="px-3 py-2 text-down">{msg}</div>}
        {wl && wl.items.length ? <QuoteTable rows={syms.map((s) => quotes[s] || { symbol: s, status: "UNAVAILABLE", source: "", last: null } as any)} names={names} onRemove={remove} />
          : <Empty>Empty watchlist. Add a symbol above.</Empty>}
      </Panel>
    </div>
  );
}
