/** Line icons (24px grid, 2px stroke, currentColor). Replaces emojis, which render differently on every OS. */
const P: Record<string, string[]> = {
  home: ["M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"],
  cart: ["M2 3h3l2.6 11.4a1 1 0 0 0 1 .8h9.2a1 1 0 0 0 1-.8L20.5 7H6", "M9.5 20h.01", "M17.5 20h.01"],
  bot: ["M5 8h14a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2z", "M12 8V4", "M12 4h.01", "M9 13.5v1", "M15 13.5v1", "M1 13v3", "M23 13v3"],
  trendUp: ["M3 17l6-6 4 4 8-8", "M15 7h6v6"],
  trendDown: ["M3 7l6 6 4-4 8 8", "M15 17h6v-6"],
  shield: ["M12 3 4.5 6v5.5c0 4.6 3.1 8.2 7.5 9.5 4.4-1.3 7.5-4.9 7.5-9.5V6z"],
  shieldCheck: ["M12 3 4.5 6v5.5c0 4.6 3.1 8.2 7.5 9.5 4.4-1.3 7.5-4.9 7.5-9.5V6z", "m9 12 2 2 4-4"],
  sparkles: ["M12 3l1.7 4.6L18.5 9.3l-4.8 1.7L12 15.6l-1.7-4.6L5.5 9.3l4.8-1.7z", "M19 15l.7 1.8L21.5 17.5l-1.8.7L19 20l-.7-1.8-1.8-.7 1.8-.7z"],
  rocket: ["M9 15l-3-3c1.2-4.4 5.2-9 12-9 0 6.8-4.6 10.8-9 12z", "M6 12H3l2-4h4", "M12 18v3l4-2v-4", "M14.5 9.5h.01"],
  repeat: ["M17 2l4 4-4 4", "M3 11V9a3 3 0 0 1 3-3h15", "M7 22l-4-4 4-4", "M21 13v2a3 3 0 0 1-3 3H3"],
  layers: ["M12 2 2 7l10 5 10-5z", "M2 17l10 5 10-5", "M2 12l10 5 10-5"],
  zap: ["M13 2 3 14h8l-1 8 10-12h-8z"],
  mountain: ["M3 20 10 8l4 6 2-3 5 9z"],
  minimize: ["M4 14h6v6", "M20 10h-6V4", "M14 10l7-7", "M3 21l7-7"],
  briefcase: ["M5 7h14a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V9a2 2 0 0 1 2-2z", "M9 7V5a2 2 0 0 1 2-2h2a2 2 0 0 1 2 2v2", "M3 13h18"],
  search: ["M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14z", "m20 20-3.5-3.5"],
  clock: ["M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z", "M12 7v5l3 2"],
  target: ["M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z", "M12 17a5 5 0 1 0 0-10 5 5 0 0 0 0 10z", "M12 12h.01"],
  arrowUp: ["M12 19V5", "m5 12 7-7 7 7"],
  arrowDown: ["M12 5v14", "m19 12-7 7-7-7"],
  alert: ["M12 3 2 20h20z", "M12 9v5", "M12 17h.01"],
  thought: ["M21 12a8 8 0 0 1-11.6 7.1L3 21l1.9-6.4A8 8 0 1 1 21 12z"],
  x: ["M6 6l12 12", "M18 6 6 18"],
  wallet: ["M4 6h15a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a1 1 0 0 1 1-1z", "M3 7V6a2 2 0 0 1 2-2h11", "M16 13h.01"],
  play: ["M7 4v16l13-8z"],
  pause: ["M8 5v14", "M16 5v14"],
  stop: ["M6 6h12v12H6z"],
  refresh: ["M21 12a9 9 0 1 1-2.6-6.4L21 8", "M21 3v5h-5"],
  plus: ["M12 5v14", "M5 12h14"],
  sun: ["M12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8z", "M12 2v2", "M12 20v2", "M4.9 4.9l1.4 1.4", "M17.7 17.7l1.4 1.4", "M2 12h2", "M20 12h2", "M4.9 19.1l1.4-1.4", "M17.7 6.3l1.4-1.4"],
  moon: ["M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"],
  help: ["M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z", "M9.5 9a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.6V14", "M12 17h.01"],
  globe: ["M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z", "M3 12h18", "M12 3c2.5 2.7 3.8 5.7 3.8 9s-1.3 6.3-3.8 9c-2.5-2.7-3.8-5.7-3.8-9S9.5 5.7 12 3z"],
};

export type IconName = keyof typeof P;

export default function Icon({ name, size = 16, className = "", strokeWidth = 2 }:
  { name: IconName | string; size?: number; className?: string; strokeWidth?: number }) {
  const paths = P[name] || P.thought;
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth}
      strokeLinecap="round" strokeLinejoin="round" className={`inline-block shrink-0 ${className}`} aria-hidden="true">
      {paths.map((d, i) => <path key={i} d={d} />)}
    </svg>
  );
}

/** A tinted rounded tile holding an icon, used for robots and strategies. */
export function IconTile({ name, size = 18, tone = "acc" }: { name: string; size?: number; tone?: "acc" | "up" | "down" | "dim" }) {
  const cls = tone === "up" ? "bg-up/10 text-up" : tone === "down" ? "bg-down/10 text-down" : tone === "dim" ? "bg-line text-dim" : "bg-acc/15 text-acc";
  return <span className={`inline-flex items-center justify-center rounded-lg ${cls}`} style={{ width: size + 18, height: size + 18 }}><Icon name={name} size={size} /></span>;
}
