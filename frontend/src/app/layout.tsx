import "./globals.css";
import type { Metadata } from "next";
import type { ReactNode } from "react";

export const metadata: Metadata = {
  title: "Ghost Capital (practice trading)",
  description: "Simulated trading workstation. Paper money only.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        {/* apply the saved light/dark theme before the first paint (no flash) */}
        <script dangerouslySetInnerHTML={{ __html: "try{document.documentElement.dataset.theme=localStorage.getItem('pt_theme')==='light'?'light':'dark'}catch(e){}" }} />
      </head>
      <body>{children}</body>
    </html>
  );
}
