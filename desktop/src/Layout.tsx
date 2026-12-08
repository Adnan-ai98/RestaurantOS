import { NavLink, Outlet, Navigate } from 'react-router-dom'
import * as Icons from 'lucide-react'
import { useAuth } from '@/store/auth'
import { visibleNav } from '@/lib/nav'
import { SyncBadge } from '@/features/sync/SyncBadge'
import { Button } from '@/ui'
import { useEffect, useState } from 'react'
import { api } from '@/lib/api'

export function Layout() {
  const { session, can, branchId, setBranch, logout } = useAuth()
  const [dark, setDark] = useState(localStorage.getItem('ros.dark') === '1')
  useEffect(() => { document.documentElement.classList.toggle('dark', dark); localStorage.setItem('ros.dark', dark ? '1' : '0') }, [dark])
  if (!session) return <Navigate to="/login" replace />
  const groups = Object.entries(visibleNav(can).reduce<Record<string, ReturnType<typeof visibleNav>>>((a, n) => ((a[n.group] ??= []).push(n), a), {}))
  return <div className="flex h-screen">
    <aside className="flex w-64 shrink-0 flex-col bg-ink-900 p-4 text-ink-200"><div className="mb-6 flex items-center gap-2 px-2 text-lg font-semibold text-white"><Icons.Flame className="h-6 w-6 text-brand-500" />RestaurantOS</div>
      <nav className="flex-1 space-y-5 overflow-y-auto">{groups.map(([g, items]) => <div key={g}><p className="mb-1 px-2 text-[11px] font-semibold uppercase tracking-wider text-ink-500">{g}</p>
        {items.map((n) => { const Icon = (Icons as any)[n.icon] ?? Icons.Circle; return <NavLink key={n.to} to={n.to} end={n.to === '/'} className={({ isActive }) => `flex items-center gap-3 rounded-xl px-3 py-2 text-sm ${isActive ? 'bg-brand-500 text-white' : 'hover:bg-ink-800'}`}><Icon className="h-4 w-4" />{n.label}</NavLink> })}</div>)}</nav>
      <div className="mt-4 border-t border-ink-800 pt-3 text-xs"><p className="font-medium text-white">{session.user.username}</p><p className="capitalize text-ink-500">{session.role.replace('_', ' ')}</p>
        <Button variant="ghost" size="sm" className="mt-2 w-full justify-start text-ink-300" onClick={() => { api('/auth/logout/', { method: 'POST', body: {} }).catch(() => {}); logout() }}><Icons.LogOut className="h-4 w-4" />Sign out</Button></div></aside>
    <div className="flex min-w-0 flex-1 flex-col"><div className="flex h-14 items-center justify-between border-b border-ink-100 bg-white px-6 dark:border-ink-800 dark:bg-ink-900">
      <select aria-label="Branch" value={branchId ?? ''} onChange={(e) => setBranch(e.target.value)} className="h-9 rounded-xl border border-ink-200 bg-transparent px-3 text-sm dark:border-ink-700">{session.branches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}</select><div className="flex items-center gap-3"><Button variant="ghost" size="sm" aria-label="Toggle dark mode" onClick={() => setDark(!dark)}>{dark ? <Icons.Sun className="h-4 w-4" /> : <Icons.Moon className="h-4 w-4" />}</Button><SyncBadge /></div></div>
      <main className="flex-1 overflow-y-auto p-6"><Outlet /></main></div></div>
}
export function Guard({ perm, children }: { perm: string; children: JSX.Element }) {
  const can = useAuth((s) => s.can)
  return can(perm) ? children : <div className="p-10 text-center"><h2 className="text-lg font-semibold">Access denied</h2><p className="text-sm text-ink-500">Your role does not include {perm}.</p></div>
}
