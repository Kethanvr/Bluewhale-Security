import Link from 'next/link';
import { Home, History, Shield, GitBranch } from 'lucide-react';

export default function Sidebar() {
  return (
    <aside className="w-64 border-r border-[#1e1e2e] bg-[#0a0a0f] flex flex-col p-4 h-full min-h-screen">
      <div className="flex items-center space-x-2 mb-8 px-2">
        <span className="text-3xl">🐋</span>
        <h1 className="text-2xl font-bold font-syne text-[#00d4ff]">BlueWhale</h1>
      </div>
      
      <div className="flex-1 space-y-2">
        <Link href="/" className="flex items-center space-x-3 px-3 py-2 rounded-lg hover:bg-[#1e1e2e] text-slate-300 hover:text-white transition-colors">
          <Home className="w-5 h-5" />
          <span>Home</span>
        </Link>
        <Link href="/history" className="flex items-center space-x-3 px-3 py-2 rounded-lg hover:bg-[#1e1e2e] text-slate-300 hover:text-white transition-colors">
          <History className="w-5 h-5" />
          <span>History</span>
        </Link>
      </div>

      <div className="mt-auto border-t border-[#1e1e2e] pt-4 px-2 text-xs text-[#8892a4]">
        <p className="flex items-center gap-1 mb-2"><Shield size={12}/> Enterprise-grade security</p>
        <p>v1.0.0</p>
      </div>
    </aside>
  );
}
