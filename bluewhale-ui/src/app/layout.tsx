import type { Metadata } from "next";
import { Syne, DM_Sans, DM_Mono } from "next/font/google";
import "./globals.css";
import Sidebar from "@/components/layout/Sidebar";

const syne = Syne({
  variable: "--font-syne",
  subsets: ["latin"],
});

const dmSans = DM_Sans({
  variable: "--font-dm-sans",
  subsets: ["latin"],
});

const dmMono = DM_Mono({
  variable: "--font-dm-mono",
  weight: ["400", "500"],
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "BlueWhale Security",
  description: "Find vulnerabilities before they find you",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className={`${dmSans.variable} ${syne.variable} ${dmMono.variable} h-full antialiased dark`}
    >
      <body className="min-h-full flex font-sans bg-slate-950 text-slate-50">
        <Sidebar />
        <main className="flex-1 overflow-auto bg-[#0a0a0f] text-slate-200">
          {children}
        </main>
      </body>
    </html>
  );
}
