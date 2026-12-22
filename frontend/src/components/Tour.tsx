"use client";

import { useEffect, useState } from "react";
import Icon from "./Icon";
import WolfLogo from "./WolfLogo";

const KEY = "pt_tour_done";
export const openTour = () => window.dispatchEvent(new Event("pt-tour"));

const STEPS: { icon: string | null; title: string; body: string }[] = [
  { icon: null, title: "Welcome to Ghost Capital",
    body: "You have $100,000 of practice money to trade real US, UK and Indian shares and crypto, at real prices with real fees. Nothing here is real money and nothing is sent to a broker, so you can learn without any risk." },
  { icon: "home", title: "Home: your money at a glance",
    body: "See how much you have, whether you're up or down, what you own and what happened recently, all in plain English." },
  { icon: "cart", title: "Buy & Sell",
    body: "Search a company, type how much you want to spend and confirm. If its market is closed, your order waits and goes through when it opens." },
  { icon: "bot", title: "Robots",
    body: "Pick a market and one of its 4 tested strategies, give the robot a budget, and it trades for you once a day. Every trade it makes shows up on Home." },
  { icon: "globe", title: "Markets and settings",
    body: "The strip under the menu shows which markets are open. Top right: switch to Pro mode for the full trading terminal, or between dark and light. You can replay this tour from the ? button." },
];

/** First-visit walkthrough of Simple mode. Shown once; reopened from the ? button. */
export default function Tour() {
  const [step, setStep] = useState<number | null>(null);
  useEffect(() => {
    try { if (!localStorage.getItem(KEY)) setStep(0); } catch {}
    const on = () => setStep(0);
    window.addEventListener("pt-tour", on);
    return () => window.removeEventListener("pt-tour", on);
  }, []);
  useEffect(() => {
    if (step === null) return;
    const key = (e: KeyboardEvent) => {
      if (e.key === "Escape") { try { localStorage.setItem(KEY, "1"); } catch {} setStep(null); }
      else if (e.key === "ArrowRight") setStep((s) => (s === null ? s : Math.min(s + 1, STEPS.length - 1)));
      else if (e.key === "ArrowLeft") setStep((s) => (s === null ? s : Math.max(s - 1, 0)));
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [step]);
  if (step === null) return null;
  const s = STEPS[step];
  const last = step === STEPS.length - 1;
  const done = () => { try { localStorage.setItem(KEY, "1"); } catch {} setStep(null); };
  return (
    <div className="modal-bg fixed inset-0 z-50 grid place-items-center bg-black/55 p-4" onClick={done}>
      <div role="dialog" aria-modal="true" aria-label={s.title} className="modal s-card w-[460px] max-w-full shadow-2xl" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center gap-3 mb-3">
          {s.icon ? <span className="inline-flex items-center justify-center rounded-xl bg-acc/15 text-acc w-11 h-11"><Icon name={s.icon} size={22} /></span>
            : <WolfLogo size={44} />}
          <h2 className="text-[18px] font-semibold">{s.title}</h2>
        </div>
        <p className="text-[14px] leading-relaxed text-dim">{s.body}</p>
        <div className="flex items-center mt-5">
          <div className="flex gap-1.5">
            {STEPS.map((_, i) => <span key={i} className={`h-1.5 rounded-full ${i === step ? "w-5 bg-acc" : "w-1.5 bg-line2"}`} />)}
          </div>
          <div className="ml-auto flex gap-2">
            {!last && <button className="s-btn !py-1.5 !px-3 !text-[13px] !border-transparent !bg-transparent text-dim" onClick={done}>Skip</button>}
            {step > 0 && <button className="s-btn !py-1.5 !px-3 !text-[13px]" onClick={() => setStep(step - 1)}>Back</button>}
            <button className="s-btn s-pri !py-1.5 !px-4 !text-[13px]" onClick={() => (last ? done() : setStep(step + 1))}>{last ? "Start trading" : "Next"}</button>
          </div>
        </div>
      </div>
    </div>
  );
}
