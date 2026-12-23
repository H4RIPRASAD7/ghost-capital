/** Market playbooks: 4 strategies per market, chosen by backtesting on real daily data.
 *  The numbers live in playbook-stats.ts, generated from the backtest runs (see ARCHITECTURE.md). */
import { STATS, TESTED } from "./playbook-stats";
import { SCAN_STATS, SCAN_TESTED } from "./scanner-stats";

export type MarketKey = "us" | "uk" | "in" | "crypto";

export const MARKETS: { key: MarketKey; label: string; short: string; symbols: string[]; note: string }[] = [
  { key: "us", label: "US stocks", short: "US", symbols: ["SPY", "QQQ", "AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "JPM"],
    note: "The S&P 500 and Nasdaq funds plus 7 large US companies. Trades in dollars, open 2:30pm to 9pm UK time." },
  { key: "uk", label: "UK stocks", short: "UK", symbols: ["ISF.L", "SHEL.L", "AZN.L", "HSBA.L", "ULVR.L", "BP.L", "GSK.L", "RIO.L"],
    note: "The FTSE 100 fund plus 7 big London companies. Trades in pounds; every buy pays 0.5% stamp duty, so slow strategies work best." },
  { key: "in", label: "Indian stocks", short: "India", symbols: ["NIFTYBEES.NS", "RELIANCE.NS", "TCS.NS", "INFY.NS", "HDFCBANK.NS", "ICICIBANK.NS", "SBIN.NS"],
    note: "The Nifty 50 fund plus 6 leading NSE companies. Trades in rupees, open 3:45am to 10am UK time." },
  { key: "crypto", label: "Crypto", short: "Crypto", symbols: ["BTC-USD", "ETH-USD", "SOL-USD"],
    note: "Bitcoin, Ethereum and Solana. Open 24/7 and far more volatile than shares." },
];

export type Play = {
  id: string; market: MarketKey; strategy: string; params: Record<string, number>; stop: number;
  name: string; icon: string; what: string; why: string;
};

/** Plain-English descriptions of every candidate. Which 4 show per market comes from PICKS below. */
const CANDIDATES: Record<string, Omit<Play, "id" | "market">> = {
  tf200: { strategy: "trend_filter", params: {}, stop: 4, name: "200-day Trend Filter", icon: "shield",
    what: "Owns a share while its price is above its 200-day average and steps aside when it drops below.",
    why: "One of the oldest market-timing rules. It tends to sit out the worst crashes." },
  tf100: { strategy: "trend_filter", params: { sma_n: 100 }, stop: 4, name: "100-day Trend Filter", icon: "shield",
    what: "Like the 200-day filter but reacts faster: owns a share while it is above its 100-day average.",
    why: "Gets back in sooner after a dip, at the cost of a few more false alarms." },
  gc: { strategy: "golden_cross", params: {}, stop: 4, name: "Golden Cross", icon: "sparkles",
    what: "Buys when the 50-day average rises above the 200-day average and sells on the reverse 'death cross'.",
    why: "Very few trades, so fees and stamp duty barely matter." },
  tsm6: { strategy: "ts_momentum", params: {}, stop: 4, name: "6-Month Momentum", icon: "rocket",
    what: "Owns a share while it is up over the last 6 months and above its 50-day average; sells when the 6-month return turns negative.",
    why: "'Time-series momentum': assets that have been rising tend to keep rising for a while." },
  tsm12: { strategy: "ts_momentum", params: { lookback: 252, confirm: 0 }, stop: 4, name: "12-Month Momentum", icon: "rocket",
    what: "Owns a share while it is up over the last 12 months; sells when the yearly return turns negative.",
    why: "The classic 12-month momentum signal used by trend-following funds." },
  ema: { strategy: "trend", params: { fast: 20, slow: 50, adx_min: 0 }, stop: 4, name: "Moving-Average Trend", icon: "trendUp",
    what: "Buys when the 20-day average crosses above the 50-day average and sells when it crosses back below.",
    why: "Catches medium-term trends a few weeks after they start." },
  ibs: { strategy: "ibs", params: {}, stop: 4, name: "Bounce After a Weak Close", icon: "repeat",
    what: "In an uptrend, buys a day that closes near its low and sells on the next strong close, usually within days.",
    why: "Weak closes in strong markets tend to bounce. Busy, so it only suits markets with low trading costs." },
  rsi2: { strategy: "rsi2", params: {}, stop: 4, name: "Short Dip in an Uptrend", icon: "cart",
    what: "Buys a sharp 2-3 day pullback while the long-term trend is up and sells into the bounce.",
    why: "Short-term pullbacks inside long uptrends often reverse." },
  mr: { strategy: "mean_reversion", params: {}, stop: 3, name: "Bollinger Dip", icon: "cart",
    what: "Buys when the price falls below its lower Bollinger Band with RSI oversold, sells when it returns to the middle band.",
    why: "Stretched moves tend to snap back. Small, steady gains with small drops." },
  turtle: { strategy: "breakout", params: { lookback: 55, exit_lookback: 20, atr_buffer: 0, rvol_min: 0 }, stop: 4, name: "Turtle Breakout", icon: "layers",
    what: "Buys a new 55-day high and sells on a 20-day low.",
    why: "The rule set made famous by the 'Turtle Traders' in the 1980s. Few trades, rides big moves." },
  don20: { strategy: "breakout", params: { lookback: 20, exit_lookback: 10, atr_buffer: 0, rvol_min: 0 }, stop: 3, name: "20-day Breakout", icon: "layers",
    what: "Buys a new 20-day high and sells on a 10-day low.",
    why: "A faster breakout rule that suits fast-moving markets like crypto." },
  mom: { strategy: "momentum", params: {}, stop: 3, name: "Momentum Surge", icon: "zap",
    what: "Buys strong 10-day gains backed by heavy trading volume above the 50-day average; sells when momentum fades.",
    why: "Strong, high-volume moves in crypto tend to carry on for a while." },
  hi52: { strategy: "near_high", params: {}, stop: 4, name: "52-Week High", icon: "mountain",
    what: "Buys shares trading within 5% of their 52-week high in an uptrend; sells below the 100-day average.",
    why: "Stocks near their yearly high tend to keep leading." },
  hold: { strategy: "buy_hold", params: {}, stop: 8, name: "Buy and Hold", icon: "briefcase",
    what: "Simply buys the shares and keeps them, like an index investor. Only a very wide safety net (8× the normal daily move) ever sells, and it buys back the next day.",
    why: "Where timing rules can't beat the market after costs, owning it is the honest best choice." },
  sq: { strategy: "squeeze", params: {}, stop: 3, name: "Squeeze Breakout", icon: "minimize",
    what: "Waits for a quiet, tight trading range and buys the break higher.",
    why: "Calm periods are often followed by big moves." },
};

export const PICKS: Record<MarketKey, string[]> = (() => {
  const out = {} as Record<MarketKey, string[]>;
  for (const m of MARKETS) out[m.key] = (STATS[m.key] || []).map((s) => s.id);
  return out;
})();

export function playsFor(market: MarketKey): (Play & { stats: (typeof STATS)[MarketKey][number] })[] {
  return (STATS[market] || []).filter((s) => CANDIDATES[s.id]).map((s) => ({ id: `${market}-${s.id}`, market, ...CANDIDATES[s.id], stats: s }));
}

export function findPlay(id: string | null | undefined) {
  if (!id) return null;
  const [m] = id.split("-") as [MarketKey];
  return playsFor(m).find((p) => p.id === id) || null;
}

/** Icon for a running robot's strategy + params. */
// ---------- scanner robots ----------
export const SCANNER = {
  name: "Market Scanner", icon: "search",
  what: (top: number, size: number) => `Every day it ranks all ${size} of the market's biggest companies by how much they rose over the last 6 months (leaving out the last month), then owns the top ${top} that are in an uptrend.`,
  why: "Momentum: shares that have been beating the rest tend to keep doing so for a while. Once a month it swaps out companies that slipped well down the ranking.",
};
export const SCAN_LIST_NAME: Record<string, string> = { us: "S&P 100", uk: "FTSE 100", in: "Nifty 50" };

export function scannerFor(market: MarketKey) {
  const st = SCAN_STATS[market];
  if (!st) return null;
  return { id: `${market}-scan`, market, strategy: "scanner", params: { ...st.params }, stats: st };
}

export function playIcon(strategy: string, params: Record<string, number> = {}): string | null {
  if (strategy === "scanner") return SCANNER.icon;
  for (const c of Object.values(CANDIDATES)) {
    if (c.strategy === strategy && Object.entries(c.params).every(([k, v]) => params[k] === v)) return c.icon;
  }
  return null;
}

/** Friendly name for a running robot's strategy + params. */
export function playName(strategy: string, params: Record<string, number> = {}): string | null {
  if (strategy === "scanner") return SCANNER.name;
  for (const c of Object.values(CANDIDATES)) {
    if (c.strategy !== strategy) continue;
    if (Object.entries(c.params).every(([k, v]) => params[k] === v)) return c.name;
  }
  return null;
}

export { TESTED, SCAN_TESTED };
