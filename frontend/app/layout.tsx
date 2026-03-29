import type { Metadata } from "next";
import { DM_Mono, DM_Sans, DM_Serif_Display } from "next/font/google";
import "./globals.css";
import { ApiConnectionPanel } from "@/components/ApiConnectionPanel";
import { Nav } from "@/components/Nav";
import { ThemeToggle } from "@/components/ThemeToggle";

const sans = DM_Sans({ subsets: ["latin"], variable: "--font-geist" });
const display = DM_Serif_Display({ subsets: ["latin"], weight: "400", variable: "--font-instrument" });
const mono = DM_Mono({ subsets: ["latin"], weight: "400", variable: "--font-geist-mono" });

export const metadata: Metadata = {
  title: "APEX — Sales & Marketing OS",
  description: "AI-powered sales and marketing operating system",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" data-theme="dark" suppressHydrationWarning>
      <body className={`${sans.variable} ${display.variable} ${mono.variable} font-sans antialiased`}>
        <header className="flex items-center justify-between px-6 py-5">
          <div>
            <h1 className="font-display text-2xl tracking-tight text-[var(--text-primary)]">APEX</h1>
            <p className="text-sm text-[var(--text-secondary)]">Intelligence · Prospecting · Outreach · Pipeline</p>
          </div>
          <ThemeToggle />
        </header>
        <Nav />
        <main className="mx-auto min-h-[60vh] max-w-7xl px-6 py-10">{children}</main>
        <footer className="mx-auto max-w-7xl border-t border-[var(--border-default)] px-6 py-6 text-xs text-[var(--text-muted)]">
          <p>
            Default API: <code className="font-mono text-[var(--accent)]">{process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"}</code>
            {" · "}
            You can override the URL and APEX key in the panel below (stored in this browser). For server-side env keys, see{" "}
            <code className="font-mono">NEXT_PUBLIC_APEX_API_KEY</code> / <code className="font-mono">APEX_API_KEY</code>.
          </p>
          <ApiConnectionPanel />
        </footer>
      </body>
    </html>
  );
}
