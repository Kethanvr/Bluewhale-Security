"use client";

import Link from 'next/link';
import { Home, History, Shield } from 'lucide-react';
import SettingsDialog from './SettingsDialog';

export default function Sidebar() {
  return (
    <aside className="w-64 border-r border-border bg-background flex flex-col p-4 h-full min-h-screen">
      <div className="flex items-center space-x-2 mb-8 px-2 justify-between">
        <div className="flex items-center space-x-2">
          <span className="text-3xl">🐋</span>
          <div className="flex flex-col">
          <h1 className="text-2xl font-bold font-syne text-primary leading-none">BlueWhale</h1>
          <span className="text-[10px] font-bold text-primary/70 tracking-[0.2em] uppercase mt-1">Security</span>
        </div>
        </div>
      </div>
      
      <div className="flex-1 space-y-2">
        <Link href="/" className="flex items-center space-x-3 px-3 py-2 rounded-lg hover:bg-muted text-muted-foreground hover:text-foreground transition-colors">
          <Home className="w-5 h-5" />
          <span>Home</span>
        </Link>
        <Link href="/history" className="flex items-center space-x-3 px-3 py-2 rounded-lg hover:bg-muted text-muted-foreground hover:text-foreground transition-colors">
          <History className="w-5 h-5" />
          <span>History</span>
        </Link>
      </div>

      <div className="mt-auto border-t border-border pt-4 px-2 text-xs text-muted-foreground space-y-3">
        <SettingsDialog />
        <p className="flex items-center gap-1 mb-2 whitespace-normal break-words leading-tight"><Shield size={12} className="shrink-0"/> <span>Enterprise-grade security</span></p>
        <p>v1.0.0</p>
      </div>
    </aside>
  );
}
