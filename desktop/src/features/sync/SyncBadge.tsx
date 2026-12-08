import { useEffect, useState } from 'react'
import { Wifi, WifiOff, RefreshCw } from 'lucide-react'
import { Badge, Button, Modal } from '@/ui'
declare global { interface Window { ros?: any } }
interface S { online: boolean; lastSync: string | null; pending: number; synced: number; failed: number; failedEvents: { event_id: string; type: string; error: string }[] }
export function SyncBadge() {
  const [s, setS] = useState<S | null>(null); const [open, setOpen] = useState(false)
  useEffect(() => { if (!window.ros) return; window.ros.syncStatus().then(setS); return window.ros.onSyncChange(setS) }, [])
  if (!window.ros) return <Badge tone="info">Browser mode</Badge>
  if (!s) return null
  const tone = !s.online ? 'warn' : s.failed ? 'danger' : 'ok'
  return <><button onClick={() => setOpen(true)} aria-label="Sync status"><Badge tone={tone}>{s.online ? <Wifi className="mr-1 h-3 w-3" /> : <WifiOff className="mr-1 h-3 w-3" />}{s.online ? 'Online' : 'Offline'} · {s.pending} pending{s.failed ? ` · ${s.failed} failed` : ''}</Badge></button>
    <Modal open={open} title="Synchronization" onClose={() => setOpen(false)} footer={<><Button variant="secondary" onClick={() => window.ros.retryFailed().then(setS)} disabled={!s.failed}>Retry failed</Button><Button onClick={() => window.ros.syncNow().then(setS)}><RefreshCw className="h-4 w-4" />Sync now</Button></>}>
      <dl className="grid grid-cols-2 gap-2 text-sm"><dt className="text-ink-500">Status</dt><dd>{s.online ? 'Connected' : 'Offline – orders are saved locally'}</dd><dt className="text-ink-500">Last sync</dt><dd>{s.lastSync ?? 'never'}</dd><dt className="text-ink-500">Pending</dt><dd>{s.pending}</dd><dt className="text-ink-500">Synced</dt><dd>{s.synced}</dd></dl>
      {s.failedEvents.length > 0 && <div className="mt-4"><h3 className="mb-2 text-sm font-semibold">Conflicts / failures</h3><ul className="space-y-2 text-sm">{s.failedEvents.map((e) => <li key={e.event_id} className="rounded-lg bg-red-50 p-2 dark:bg-red-950/30"><b>{e.type}</b>: {e.error}</li>)}</ul></div>}</Modal></>
}
