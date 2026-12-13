"use client";

import { useState } from "react";
import ChartWorkspace from "@/components/ChartWorkspace";
import { Panel } from "@/components/ui";

export default function Technical() {
  const [sym, setSym] = useState("SPY");
  return (
    <div className="p-2 h-full flex flex-col">
      <Panel className="flex-1" title="Technical analysis" bodyClass="flex flex-col" right={
        <span className="flex items-center gap-2"><span className="text-faint">Symbol</span>
          <input className="inp !py-0.5 w-32 num uppercase" defaultValue={sym} onKeyDown={(e) => e.key === "Enter" && setSym((e.target as HTMLInputElement).value.trim().toUpperCase())} />
          <span className="text-faint">Indicator maths is computed server-side and unit-tested</span></span>}>
        <ChartWorkspace symbol={sym} tall />
      </Panel>
    </div>
  );
}
