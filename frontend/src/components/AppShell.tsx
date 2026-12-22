"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { api, getToken, setToken } from "@/lib/api";
import { usePoll } from "@/lib/hooks";
import { pct, px, tone } from "@/lib/format";
import { CCYS, cmoney, useDisplayCcy } from "@/lib/ccy";
import type { Instrument, Quote, Summary } from "@/lib/types";
import { StatusBadge } from "./ui";
import WolfLogo from "./WolfLogo";
import Icon from "./Icon";
import OfflineBanner from "./OfflineBanner";
import ThemeToggle from "./ThemeToggle";
import MarketStrip from "./MarketStrip";
import Tour, { openTour } from "./Tour";
import { homeFor, useMode, type Mode } from "@/lib/mode";

const NAV: { href: string; label: string; key: string; phase?: number }[] = [
  { href: "/dashboard", label: "Dashboard", key: "DB" },
  { href: "/markets", label: "Markets", key: "MK" },
  { href: "/watchlist", label: "Watchlist", key: "WL" },
  { href: "/terminal", label: "Trading Terminal", key: "TT" },
  { href: "/portfolio", label: "Portfolio", key: "PF" },
  { href: "/orders", label: "Orders & Trades", key: "OT" },
  { href: "/screener", label: "Market Screener", key: "SC" },
  { href: "/technical", label: "Technical Analysis", key: "TA" },
  { href: "/fundamental", label: "Fundamental Analysis", key: "FA" },
  { href: "/news", label: "News & Research", key: "NW" },
  { href: "/strategy", label: "Strategy Lab", key: "SL" },
  { href: "/risk", label: "Risk Analytics", key: "RA" },
  { href: "/journal", label: "Trading Journal", key: "TJ" },
  { href: "/settings", label: "Settings", key: "ST" },
];

const ALGO_NAV: { href: string; label: string }[] = [
  { href: "/algo/overview", label: "Overview" },
  { href: "/algo/library", label: "Strategy Library" },
  { href: "/algo/builder", label: "Strategy Builder" },
  { href: "/algo/scanner", label: "Market Scanner" },
  { href: "/algo/signals", label: "Trading Signals" },
  { href: "/algo/backtest", label: "Backtesting Laboratory" },
  { href: "/algo/positions", label: "Active Positions" },
  { href: "/algo/risk", label: "Risk Management" },
  { href: "/algo/performance", label: "Performance Analytics" },
  { href: "/algo/logs", label: "Execution Logs" },
];

export default function AppShell({ children }: { children: ReactNode }) {
  const router = useRouter();
  const [ready, setReady] = useState(false);
  useEffect(() => {
    if (!getToken()) router.replace("/login");
    else setReady(true);
  }, [router]);
  const [mode] = useMode();
  if (!ready) return null;
  if (mode === "simple") return (
    <div className="h-screen flex flex-col overflow-hidden simple">
      <OfflineBanner />
      <SimpleTopBar />
      <MarketStrip />
      <main className="flex-1 min-w-0 overflow-auto"><div className="max-w-[1100px] mx-auto p-5">{children}</div></main>
      <Tour />
    </div>
  );
  return (
    <div className="h-screen flex flex-col overflow-hidden">
      <OfflineBanner />
      <TopBar />
      <div className="flex flex-1 min-h-0">
        <SideNav />
        <main className="flex-1 min-w-0 overflow-auto">{children}</main>
      </div>
    </div>
  );
}

function SideNav() {
  const path = usePathname();
  return (
    <nav className="w-[200px] shrink-0 border-r border-line bg-panel overflow-y-auto py-1">
      {NAV.map((n) => {
        const on = path.startsWith(n.href);
        return (
          <Link key={n.href} href={n.href}
            className={`flex items-center gap-2 px-3 py-[7px] text-[12px] border-l-2 ${on ? "border-acc bg-navy/60 text-txt" : "border-transparent text-dim hover:text-txt hover:bg-panel2"}`}>
            <span className="num text-[10.5px] w-5 text-faint">{n.key}</span>
            <span className="flex-1 truncate">{n.label}</span>
            {n.phase && <span className="num text-[9px] text-faint">P{n.phase}</span>}
          </Link>
        );
      })}
      <AlgoGroup path={path} />
      <div className="mx-3 mt-4 p-2 border border-warn/40 text-warn text-[11.5px] leading-snug">
        SIMULATED ENVIRONMENT. Paper money only. Not connected to any broker.
      </div>
    </nav>
  );
}

function AlgoGroup({ path }: { path: string }) {
  const inAlgo = path.startsWith("/algo");
  const [open, setOpen] = useState(inAlgo);
  useEffect(() => { if (inAlgo) setOpen(true); }, [inAlgo]);
  const { data: algos } = usePoll<{ status: string }[]>("/api/algo/algos", 30000);
  const running = algos?.filter((a) => a.status === "RUNNING").length || 0;
  return (
    <div className="mt-1 border-t border-line pt-1">
      <button onClick={() => setOpen(!open)}
        className={`w-full flex items-center gap-2 px-3 py-[7px] text-[12px] border-l-2 ${inAlgo ? "border-acc text-txt" : "border-transparent text-dim hover:text-txt hover:bg-panel2"}`}>
        <span className="num text-[10.5px] w-5 text-faint">AT</span>
        <span className="flex-1 text-left truncate font-semibold tracking-normal text-[12px]">ALGORITHMIC TRADING</span>
        {running > 0 && <span className="num text-[9px] text-up border border-up/40 px-1" title="algorithms running">{running}</span>}
        <span className="text-faint text-[9px]">{open ? "▾" : "▸"}</span>
      </button>
      {open && ALGO_NAV.map((n) => {
        const on = path.startsWith(n.href);
        return (
          <Link key={n.href} href={n.href}
            className={`flex items-center pl-10 pr-3 py-[5px] text-[12.5px] border-l-2 ${on ? "border-acc bg-navy/60 text-txt" : "border-transparent text-dim hover:text-txt hover:bg-panel2"}`}>
            <span className="truncate">{n.label}</span>
          </Link>
        );
      })}
    </div>
  );
}

function TopBar() {
  const { data: status } = usePoll<{ sessions: { market: string; open: boolean; hours: string; holidays_modelled: boolean }[] }>("/api/market/status", 60000);
  const { data: ticker } = usePoll<Quote[]>("/api/market/ticker", 15000);
  const { data: acct } = usePoll<Summary>("/api/account/summary", 15000);
  const [ccy, setCcy] = useDisplayCcy();
  return (
    <header className="shrink-0 border-b border-line bg-panel">
      <div className="flex items-center h-10 px-3 gap-4">
        <Link href="/dashboard" className="flex items-center gap-2 shrink-0">
          <WolfLogo size={20} />
          <span className="font-semibold tracking-wide text-[13px]">GHOST<span className="text-acc">CAPITAL</span></span>
          <span className="border border-warn/50 text-warn text-[10.5px] px-1 num">SIMULATED</span>
        </Link>
        <div className="flex gap-2.5 shrink-0">
          {status?.sessions.map((s) => (
            <span key={s.market} className="flex items-center gap-1 num text-[11.5px] text-dim"
              title={`${s.market} ${s.hours}${s.holidays_modelled ? "" : " (holidays not modelled)"}`}>
              <span className={`w-1.5 h-1.5 rounded-full ${s.open ? "bg-up" : "bg-faint"}`} />{s.market}
            </span>
          ))}
        </div>
        <SymbolSearch />
        <div className="flex-1" />
        {acct && (
          <div className="flex gap-4 num text-[12.5px] shrink-0 items-center">
            <span><span className="lbl mr-1.5">Equity</span>{cmoney(acct.equity, ccy, acct.fx)}</span>
            <span className={tone(acct.daily_pnl)}><span className="lbl mr-1.5">Day</span>{cmoney(acct.daily_pnl, ccy, acct.fx, true)}</span>
            <span><span className="lbl mr-1.5">BP</span>{cmoney(acct.buying_power, ccy, acct.fx)}</span>
            <span className="flex border border-line2" title="Display currency for account totals (the account is kept in USD)">
              {CCYS.map((c) => <button key={c} onClick={() => setCcy(c)} className={`px-1.5 text-[11px] ${ccy === c ? "bg-navy text-txt" : "text-faint hover:text-txt"}`}>{c}</button>)}
            </span>
          </div>
        )}
        <ThemeToggle />
        <ModeSwitch />
        <Notifications />
        <Profile />
      </div>
      <div className="flex items-center h-7 border-t border-line overflow-x-auto px-3 gap-5">
        {ticker?.map((q) => (
          <Link key={q.symbol} href={`/terminal?symbol=${encodeURIComponent(q.symbol)}`} className="flex items-center gap-1.5 shrink-0 num text-[12px]">
            <span className="text-dim">{q.symbol.replace("^", "").replace("=X", "").replace("=F", "")}</span>
            <span>{px(q.last)}</span>
            <span className={tone(q.change_pct)}>{pct(q.change_pct)}</span>
            {q.status !== "DELAYED" && <StatusBadge status={q.status} source={q.source} asOf={q.as_of} />}
          </Link>
        ))}
        {!ticker && <span className="text-faint">loading market data…</span>}
        <span className="ml-auto shrink-0 text-faint text-[11px]">Prices labelled LIVE / DLY (delayed) / N/A</span>
      </div>
    </header>
  );
}

/** Close a menu on a click outside it or on Escape. */
function useDismiss(open: boolean, ref: { current: HTMLElement | null }, close: () => void) {
  useEffect(() => {
    if (!open) return;
    const down = (e: MouseEvent) => { if (ref.current && !ref.current.contains(e.target as Node)) close(); };
    const key = (e: KeyboardEvent) => { if (e.key === "Escape") close(); };
    document.addEventListener("mousedown", down); document.addEventListener("keydown", key);
    return () => { document.removeEventListener("mousedown", down); document.removeEventListener("keydown", key); };
  }, [open, ref, close]);
}

function SymbolSearch() {
  const router = useRouter();
  const [q, setQ] = useState("");
  const [res, setRes] = useState<Instrument[]>([]);
  const [open, setOpen] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  useEffect(() => {
    if (!q) { setRes([]); return; }
    const t = setTimeout(() => api<Instrument[]>(`/api/market/instruments?q=${encodeURIComponent(q)}&limit=12`).then(setRes).catch(() => {}), 150);
    return () => clearTimeout(t);
  }, [q]);
  const go = async (sym: string) => {
    setOpen(false); setQ(""); setMsg(null);
    router.push(`/terminal?symbol=${encodeURIComponent(sym)}`);
  };
  const lookup = async () => {
    try { const i = await api<Instrument>("/api/market/instruments/resolve", { method: "POST", body: { symbol: q } }); go(i.symbol); }
    catch (e: any) { setMsg(e.message); }
  };
  return (
    <div className="relative w-[260px] shrink-0">
      <input className="inp w-full num uppercase" placeholder="Search symbol  (e.g. AAPL, ^NSEI, BTC-USD)" value={q}
        onChange={(e) => { setQ(e.target.value); setOpen(true); setMsg(null); }}
        onFocus={() => setOpen(true)} onBlur={() => setTimeout(() => setOpen(false), 150)}
        onKeyDown={(e) => { if (e.key === "Enter" && q) (res[0] && res[0].symbol === q.toUpperCase() ? go(res[0].symbol) : res.length ? go(res[0].symbol) : lookup()); }} />
      {open && q && (
        <div className="pop pop-left absolute z-50 top-full mt-1 w-[380px] panel shadow-xl max-h-[360px] overflow-auto">
          {res.map((i) => (
            <button key={i.symbol} onMouseDown={() => go(i.symbol)} className="w-full flex items-center gap-2 px-2 py-1.5 hover:bg-panel2 text-left">
              <span className="num font-semibold w-24">{i.symbol}</span>
              <span className="flex-1 truncate text-dim">{i.name}</span>
              <span className="num text-[11px] text-faint">{i.asset_class.toUpperCase()}</span>
              {!i.tradable && <span className="num text-[9px] text-faint border border-line2 px-1">VIEW</span>}
            </button>
          ))}
          <button onMouseDown={lookup} className="w-full text-left px-2 py-1.5 hover:bg-panel2 text-acc border-t border-line">
            Look up “{q.toUpperCase()}” at data provider…
          </button>
          {msg && <div className="px-2 py-1.5 text-down">{msg}</div>}
        </div>
      )}
    </div>
  );
}

function Notifications() {
  const { data, reload } = usePoll<{ id: number; level: string; title: string; body: string; read: boolean; time: string }[]>("/api/notifications", 15000);
  const [open, setOpen] = useState(false);
  const unread = data?.filter((n) => !n.read).length || 0;
  const ref = useRef<HTMLDivElement>(null);
  useDismiss(open, ref, () => setOpen(false));
  return (
    <div className="relative" ref={ref}>
      <button className="btn relative" onClick={async () => { setOpen(!open); if (!open && unread) { await api("/api/notifications/read-all", { method: "POST" }); reload(); } }}>
        Alerts{unread > 0 && <span className="ml-1.5 bg-down text-white num px-1 text-[11px]">{unread}</span>}
      </button>
      {open && (
        <div className="pop absolute right-0 top-full mt-1 w-[360px] max-h-[420px] overflow-auto panel z-50 shadow-xl">
          {!data?.length && <div className="p-4 text-faint">No notifications yet.</div>}
          {data?.map((n) => (
            <div key={n.id} className="px-3 py-2 border-b border-line">
              <div className={"break-words " + (n.level === "error" ? "text-down" : n.level === "warn" ? "text-warn" : "text-txt")}>{n.title}</div>
              {n.body && <div className="text-dim text-[12px] mt-0.5 break-words">{n.body}</div>}
              <div className="text-faint text-[11px] num mt-0.5">{new Date(n.time).toLocaleString()}</div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function Profile() {
  const { data } = usePoll<{ display_name: string; email: string }>("/api/auth/me", 0);
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useDismiss(open, ref, () => setOpen(false));
  return (
    <div className="relative" ref={ref}>
      <button className="btn max-w-[180px] truncate" onClick={() => setOpen(!open)} title={data?.display_name}>{data?.display_name || "Account"}</button>
      {open && (
        <div className="pop absolute right-0 top-full mt-1 w-[220px] panel z-50 shadow-xl">
          <div className="px-3 py-2 text-dim border-b border-line truncate">{data?.email}</div>
          <Link href="/settings" className="block px-3 py-2 hover:bg-panel2">Settings</Link>
          <button className="w-full text-left px-3 py-2 hover:bg-panel2 text-down" onClick={() => { setToken(null); location.href = "/login"; }}>Sign out</button>
        </div>
      )}
    </div>
  );
}


function ModeSwitch({ big = false }: { big?: boolean }) {
  const [mode, setMode] = useMode();
  const router = useRouter();
  const go = (m: Mode) => { if (m === mode) return; setMode(m); router.push(homeFor(m)); };
  const b = big ? "px-3 py-1 text-[12.5px]" : "px-1.5 text-[11.5px]";
  return (
    <span className={`flex border border-line2 shrink-0 ${big ? "rounded-full overflow-hidden" : ""}`}
      title="Simple = plain-English pages for beginners. Pro = the full trading terminal.">
      {(["simple", "pro"] as Mode[]).map((m) => (
        <button key={m} onClick={() => go(m)} className={`${b} ${mode === m ? "bg-acc/30 text-txt" : "text-faint hover:text-txt"}`}>
          {m === "simple" ? "Simple" : "Pro"}
        </button>
      ))}
    </span>
  );
}

const SIMPLE_NAV = [
  { href: "/simple", label: "Home", icon: "home" },
  { href: "/simple/trade", label: "Buy & Sell", icon: "cart" },
  { href: "/simple/robots", label: "Robots", icon: "bot" },
];

function SimpleTopBar() {
  const path = usePathname();
  const [ccy, setCcy] = useDisplayCcy();
  return (
    <header className="shrink-0 border-b border-line bg-panel">
      <div className="max-w-[1100px] mx-auto flex items-center h-14 px-5 gap-5">
        <Link href="/simple" className="flex items-center gap-2 shrink-0">
          <WolfLogo size={30} />
          <span className="font-semibold text-[16px]">Ghost<span className="text-acc">Capital</span></span>
        </Link>
        <span className="text-warn text-[12.5px] border border-warn/40 rounded-full px-2 py-0.5" title="No real money is used. Nothing is sent to a real broker.">Practice money, not real</span>
        <nav className="flex gap-1">
          {SIMPLE_NAV.map((n) => {
            const on = n.href === "/simple" ? path === "/simple" : path.startsWith(n.href);
            return <Link key={n.href} href={n.href}
              className={`flex items-center gap-2 px-3 py-1.5 rounded-lg text-[14px] ${on ? "bg-navy text-txt" : "text-dim hover:text-txt hover:bg-panel2"}`}><Icon name={n.icon} size={16} className={on ? "text-acc" : ""} />{n.label}</Link>;
          })}
        </nav>
        <div className="flex-1" />
        <span className="flex border border-line2 rounded-full overflow-hidden" title="Show amounts in dollars, pounds or rupees">
          {CCYS.map((c) => <button key={c} onClick={() => setCcy(c)} className={`px-2.5 py-1 text-[12px] ${ccy === c ? "bg-navy text-txt" : "text-faint hover:text-txt"}`}>{c === "USD" ? "$" : c === "GBP" ? "£" : "₹"}</button>)}
        </span>
        <ThemeToggle big />
        <button onClick={openTour} title="Take the tour again" className="w-8 h-8 rounded-full border border-line2 text-dim hover:text-txt flex items-center justify-center"><Icon name="help" size={16} /></button>
        <ModeSwitch big />
        <Profile />
      </div>
    </header>
  );
}
