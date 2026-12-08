import { useEffect, useRef, useState } from 'react'; import { useQuery, useQueryClient, useMutation } from '@tanstack/react-query'
import { AlertTriangle, Clock } from 'lucide-react'
import { API_BASE, api, list } from '@/lib/api'; import { mins } from '@/lib/format'; import { useAuth } from '@/store/auth'; import { toast } from '@/store/ui'
import { PageHeader, Button, Badge, Spinner, Empty, cx } from '@/ui'

const NEXT: Record<string, string> = { pending: 'preparing', preparing: 'ready', ready: 'served' }
const LABEL: Record<string, string> = { pending: 'Start', preparing: 'Mark ready', ready: 'Served' }
const DELAY_MIN = 15

export function KitchenPage() {
  const { branchId, token } = useAuth(); const qc = useQueryClient(); const [station, setStation] = useState(''); const [now, setNow] = useState(Date.now()); const [live, setLive] = useState(false)
  const stations = useQuery({ queryKey: ['stations', branchId], queryFn: () => list<any>('/kitchen-stations/', { branch: branchId }) })
  const tickets = useQuery({ queryKey: ['tickets', branchId, station], queryFn: () => list<any>('/kitchen-tickets/', { branch: branchId, station, active: 'true' }), refetchInterval: live ? false : 5000 })
  const adv = useMutation({ mutationFn: ({ id, to }: { id: string; to: string }) => api(`/kitchen-tickets/${id}/advance/`, { body: { to } }), onSuccess: () => qc.invalidateQueries({ queryKey: ['tickets'] }), onError: (e: Error) => toast.err(e.message) })
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 15000); return () => clearInterval(t) }, [])
  const retry = useRef(0)
  useEffect(() => { // WebSocket with reconnect + resync from REST (event recovery)
    if (!branchId || !token) return; let ws: WebSocket; let stop = false
    const connect = () => { ws = new WebSocket(`${API_BASE.replace(/^http/, 'ws')}/ws/kitchen/${branchId}/?token=${token}`)
      ws.onopen = () => { setLive(true); retry.current = 0; qc.invalidateQueries({ queryKey: ['tickets'] }) }
      ws.onmessage = () => qc.invalidateQueries({ queryKey: ['tickets'] })
      ws.onclose = () => { setLive(false); if (!stop) setTimeout(connect, Math.min(1000 * 2 ** retry.current++, 15000)) } }
    connect(); return () => { stop = true; ws?.close() } }, [branchId, token, qc])
  const cols = ['pending', 'preparing', 'ready']
  return <><PageHeader title="Kitchen display" description="Live tickets by station." actions={<><Badge tone={live ? 'ok' : 'warn'}>{live ? 'Live' : 'Reconnecting – polling'}</Badge>
    <select aria-label="Station" value={station} onChange={(e) => setStation(e.target.value)} className="h-10 rounded-xl border border-ink-200 bg-transparent px-3 text-sm dark:border-ink-700"><option value="">All stations</option>{stations.data?.map((s: any) => <option key={s.id} value={s.id}>{s.name}</option>)}</select></>} />
    {tickets.isLoading ? <Spinner /> : <div className="grid gap-4 lg:grid-cols-3">{cols.map((c) => <section key={c}><h2 className="mb-2 text-sm font-semibold uppercase tracking-wide text-ink-500">{c} ({tickets.data?.filter((t: any) => t.status === c).length})</h2><div className="space-y-3">
      {tickets.data?.filter((t: any) => t.status === c).map((t: any) => { const age = mins(t.created_at, now); const late = age >= DELAY_MIN && c !== 'ready'
        return <div key={t.id} className={cx('rounded-2xl border-2 bg-ink-900 p-4 text-white', late ? 'border-danger' : c === 'ready' ? 'border-ok' : 'border-ink-700')}>
          <div className="mb-2 flex items-center justify-between"><span className="text-xl font-bold">#{t.sequence} {t.table ? `· ${t.table}` : t.order_number}</span><span className={cx('flex items-center gap-1 text-sm', late && 'text-red-400')}>{late ? <AlertTriangle className="h-4 w-4" /> : <Clock className="h-4 w-4" />}{age}m</span></div>
          <ul className="mb-3 space-y-1 text-lg">{t.items.map((i: any) => <li key={i.id}><b>{i.quantity}×</b> {i.name}{i.note && <span className="block text-sm text-amber-300">↳ {i.note}</span>}</li>)}</ul>
          <Button size="lg" className="w-full" onClick={() => adv.mutate({ id: t.id, to: NEXT[t.status] })} loading={adv.isPending}>{LABEL[t.status]}</Button></div> })}
      {!tickets.data?.some((t: any) => t.status === c) && <Empty title="Clear" />}</div></section>)}</div>}</>
}
