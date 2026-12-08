import { useState } from 'react'; import { useQuery, useQueryClient, useMutation } from '@tanstack/react-query'
import { api, list } from '@/lib/api'; import { useAuth } from '@/store/auth'; import { toast } from '@/store/ui'
import { PageHeader, Spinner, Empty, Badge, Button, Modal, Input, cx } from '@/ui'
import { ResourcePage } from '@/features/resources/ResourcePage'; import { CONFIGS } from '@/features/resources/configs'
const TONE: Record<string, string> = { available: 'border-ok bg-green-50 dark:bg-green-950/30', occupied: 'border-brand-500 bg-brand-50 dark:bg-brand-700/20', reserved: 'border-info bg-blue-50 dark:bg-blue-950/30', waiting_payment: 'border-warn bg-amber-50 dark:bg-amber-950/30', cleaning: 'border-ink-300 bg-ink-100 dark:bg-ink-800' }
export function TablesPage() {
  const [view, setView] = useState<'floor' | 'reservations'>('floor')
  return <><div className="mb-4 flex gap-1">{(['floor', 'reservations'] as const).map((v) => <Button key={v} size="sm" variant={view === v ? 'primary' : 'secondary'} className="capitalize" onClick={() => setView(v)}>{v}</Button>)}</div>{view === 'floor' ? <Floor /> : <ResourcePage cfg={CONFIGS.reservations} />}</>
}

function Floor() {
  const { branchId, can } = useAuth(); const qc = useQueryClient(); const [sel, setSel] = useState<any>(null); const [adding, setAdding] = useState(false); const [label, setLabel] = useState('')
  const areas = useQuery({ queryKey: ['areas', branchId], queryFn: () => list<any>('/dining-areas/', { branch: branchId }) })
  const tables = useQuery({ queryKey: ['tables', branchId], queryFn: () => list<any>('/tables/', { branch: branchId }), refetchInterval: 10000 })
  const orders = useQuery({ queryKey: ['table-orders', branchId], queryFn: () => list<any>('/orders/', { branch: branchId }), refetchInterval: 10000 })
  const add = useMutation({ mutationFn: () => api('/tables/', { body: { branch: branchId, area: areas.data?.[0]?.id, label, capacity: 4 } }), onSuccess: () => { setAdding(false); setLabel(''); qc.invalidateQueries({ queryKey: ['tables'] }) }, onError: (e: Error) => toast.err(e.message) })
  const active = (t: any) => orders.data?.find((o: any) => o.table === t.id && !['completed', 'cancelled'].includes(o.status))
  const move = useMutation({ mutationFn: ({ order, table }: any) => api(`/orders/${order}/move-table/`, { body: { table } }), onSuccess: () => { toast.ok('Order transferred'); setSel(null); qc.invalidateQueries() }, onError: (e: Error) => toast.err(e.message) })
  return <><PageHeader title="Tables" description="Floor plan with live status." actions={can('tables.manage') && <Button onClick={() => setAdding(true)}>Add table</Button>} />
    {tables.isLoading ? <Spinner /> : !tables.data?.length ? <Empty title="No tables yet" hint="Add dining areas and tables to start taking dine-in orders." /> :
      areas.data?.map((a: any) => <section key={a.id} className="mb-6"><h2 className="mb-2 font-semibold">{a.name}</h2><div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-6">
        {tables.data.filter((t: any) => t.area === a.id).map((t: any) => <button key={t.id} onClick={() => setSel(t)} className={cx('rounded-2xl border-2 p-4 text-left', TONE[t.status])}><p className="text-xl font-bold">{t.label}</p><p className="text-xs text-ink-500">{t.capacity} seats</p><Badge>{t.status.replace('_', ' ')}</Badge></button>)}</div></section>)}
    <Modal open={!!sel} title={`Table ${sel?.label ?? ''}`} onClose={() => setSel(null)}>{sel && (active(sel) ? <div className="space-y-3 text-sm"><p>Order <b>{active(sel).number}</b> · {active(sel).status}</p><p className="font-medium">Transfer to an available table:</p><div className="flex flex-wrap gap-2">{tables.data.filter((t: any) => t.status === 'available').map((t: any) => <Button key={t.id} variant="secondary" onClick={() => move.mutate({ order: active(sel).id, table: t.id })}>{t.label}</Button>)}</div></div> : <p className="text-sm">No active order. Start one from the POS and choose this table.</p>)}</Modal>
    <Modal open={adding} title="Add table" onClose={() => setAdding(false)} footer={<Button onClick={() => add.mutate()} loading={add.isPending} disabled={!label}>Create</Button>}><Input label="Label" value={label} onChange={(e) => setLabel(e.target.value)} /></Modal></>
}
