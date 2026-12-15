"use client";

import Icon from "./Icon";
import { useTheme } from "@/lib/theme";

export default function ThemeToggle({ big = false }: { big?: boolean }) {
  const [theme, setTheme] = useTheme();
  const next = theme === "dark" ? "light" : "dark";
  return (
    <button onClick={() => setTheme(next)} title={`Switch to ${next} mode`}
      className={`flex items-center justify-center border border-line2 text-dim hover:text-txt ${big ? "w-8 h-8 rounded-full" : "w-6 h-6"}`}>
      <Icon name={theme === "dark" ? "sun" : "moon"} size={big ? 16 : 13} />
    </button>
  );
}
