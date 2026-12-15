export const dash = "—";

export function digitsFor(v: number): number {
  const a = Math.abs(v);
  if (a >= 1000) return 2;
  if (a >= 10) return 2;
  if (a >= 1) return 4;
  return 6;
}

export function px(v: number | null | undefined, digits?: number): string {
  if (v === null || v === undefined || !isFinite(v)) return dash;
  const d = digits ?? digitsFor(v);
  return v.toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
}

export function money(v: number | null | undefined, sign = false): string {
  if (v === null || v === undefined || !isFinite(v)) return dash;
  const s = Math.abs(v).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  if (sign) return `${v > 0 ? "+" : v < 0 ? "-" : ""}$${s}`;
  return `${v < 0 ? "-" : ""}$${s}`;
}

export function pct(v: number | null | undefined, sign = true): string {
  if (v === null || v === undefined || !isFinite(v)) return dash;
  return `${sign && v > 0 ? "+" : ""}${v.toFixed(2)}%`;
}

/** Signed change, using the decimal places appropriate for the instrument's price level. */
export function chg(v: number | null | undefined, ref?: number | null): string {
  if (v === null || v === undefined || !isFinite(v)) return dash;
  return `${v > 0 ? "+" : ""}${px(v, digitsFor(ref ?? v))}`;
}

export function vol(v: number | null | undefined): string {
  if (v === null || v === undefined || !isFinite(v) || v === 0) return dash;
  if (v >= 1e9) return (v / 1e9).toFixed(2) + "B";
  if (v >= 1e6) return (v / 1e6).toFixed(2) + "M";
  if (v >= 1e3) return (v / 1e3).toFixed(1) + "K";
  return v.toFixed(0);
}

export function qty(v: number): string {
  return Number.isInteger(v) ? v.toLocaleString("en-US") : v.toLocaleString("en-US", { maximumFractionDigits: 8 });
}

/** ▲ / ▼ marker for gains and losses. */
export function arrow(v: number | null | undefined): string {
  if (v === null || v === undefined || !isFinite(v) || v === 0) return "";
  return v > 0 ? "▲ " : "▼ ";
}

/** Faint green / red row background for a position's P&L. */
export function rowTone(v: number | null | undefined): string {
  if (v === null || v === undefined || !isFinite(v) || v === 0) return "";
  return v > 0 ? "row-up" : "row-down";
}

export function tone(v: number | null | undefined): string {
  if (v === null || v === undefined || !isFinite(v) || v === 0) return "text-dim";
  return v > 0 ? "text-up" : "text-down";
}

export function ago(iso: string | null | undefined): string {
  if (!iso) return dash;
  const s = (Date.now() - new Date(iso).getTime()) / 1000;
  if (s < 60) return `${Math.max(0, Math.round(s))}s ago`;
  if (s < 3600) return `${Math.round(s / 60)}m ago`;
  if (s < 86400) return `${Math.round(s / 3600)}h ago`;
  return `${Math.round(s / 86400)}d ago`;
}

export function dt(iso: string | null | undefined): string {
  if (!iso) return dash;
  const d = new Date(iso);
  return d.toLocaleString("en-GB", { year: "2-digit", month: "short", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit" });
}
