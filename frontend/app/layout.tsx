import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import Link from "next/link";
import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "BETM Document Intelligence",
  description: "Citation-backed Q&A over BETM auction documents.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="min-h-full flex flex-col bg-slate-50 text-slate-900">
        <header className="bg-slate-900 text-slate-100">
          <div className="mx-auto max-w-5xl px-6 py-4 flex items-center justify-between">
            <div>
              <p className="text-lg font-semibold tracking-tight">
                BETM Document Intelligence
              </p>
              <p className="text-xs text-slate-400">
                Auction documentation, answered with citations
              </p>
            </div>
            <nav className="flex gap-1 text-sm font-medium">
              <Link
                href="/"
                className="px-3 py-2 rounded-md hover:bg-slate-800 transition-colors"
              >
                Pipeline
              </Link>
              <Link
                href="/chat"
                className="px-3 py-2 rounded-md hover:bg-slate-800 transition-colors"
              >
                Chat
              </Link>
              <Link
                href="/settings"
                className="px-3 py-2 rounded-md hover:bg-slate-800 transition-colors"
              >
                Settings
              </Link>
            </nav>
          </div>
        </header>
        <main className="flex-1 mx-auto w-full max-w-5xl px-6 py-8">
          {children}
        </main>
      </body>
    </html>
  );
}
