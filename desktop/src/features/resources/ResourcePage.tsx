// Config-driven CRUD screen used by modules whose workflow is plain record management
// (menu, customers, suppliers, employees, kitchen stations, tables config, units, ...). Every call hits the real API.
import { useState } from 'react'; import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Plus, Trash2 } from 'lucide-react'
import { api, list, Page } from '@/lib/api'; import { useAuth } from '@/store/auth'; import { toast } from '@/store/ui'
import { PageHeader, Button, DataTable, Modal, Input, Spinner, Empty, ErrorState, ConfirmDialog, Column } from '@/ui'

export interface Field { name: string; label: string; type?: 'text' | 'number' | 'checkbox' | 'select' | 'date'; options?: { value: string; label: string }[]; optionsFrom?: string; optionLabel?: string; required?: boolean; branch?: boolean }
export interface ResourceConfig { title: string; description: string; endpoint: string; perm: string; columns: Column<any>[]; fields: Field[]; searchable?: boolean }

export function ResourcePage({ cfg }: { cfg: ResourceConfig }) {
  const { branchId, can } = useAuth(); const qc = useQueryClient(); const [page, setPage] = useState(1); const [search, setSearch] = useState(''); const [editing, setEditing] = useState<any>(null); const [del, setDel] = useState<any>(null)
  const canManage = can(`${cfg.perm}.manage`)
  const q = useQuery({ queryKey: [cfg.endpoint, page, search, branchId], queryFn: () => api<Page<any>>(cfg.endpoint, { params: { page, search, branch: branchId } }) })
  const save = useMutation({ mutationFn: (v: any) => v.id ? api(`${cfg.endpoint}${v.id}/`, { method: 'PATCH', body: v }) : api(cfg.endpoint, { body: v }), onSuccess: () => { toast.ok('Saved'); setEditing(null); qc.invalidateQueries({ queryKey: [cfg.endpoint] }) }, onError: (e: Error) => toast.err(e.message) })
  const remove = useMutation({ mutationFn: (id: string) => api(`${cfg.endpoint}${id}/`, { method: 'DELETE' }), onSuccess: () => { toast.ok('Deleted'); qc.invalidateQueries({ queryKey: [cfg.endpoint] }) }, onError: (e: Error) => toast.err(e.message) })
  const cols: Column<any>[] = canManage ? [...cfg.columns, { key: '_a', header: '', align: 'right', render: (r) => <Button size="sm" variant="ghost" aria-label="Delete" onClick={(e) => { e.stopPropagation(); setDel(r) }}><Trash2 className="h-4 w-4" /></Button> }] : cfg.columns
  return <><PageHeader title={cfg.title} description={cfg.description} actions={<>{cfg.searchable !== false && <input aria-label="Search" placeholder="Search…" value={search} onChange={(e) => { setSearch(e.target.value); setPage(1) }} className="h-10 rounded-xl border border-ink-200 bg-transparent px-3 text-sm dark:border-ink-700" />}{canManage && <Button onClick={() => setEditing({})}><Plus className="h-4 w-4" />New</Button>}</>} />
    {q.isLoading ? <Spinner /> : q.error ? <ErrorState error={q.error} retry={() => q.refetch()} /> : !q.data?.results.length ? <Empty title={`No ${cfg.title.toLowerCase()} yet`} /> : <DataTable columns={cols} rows={q.data.results} page={page} onPage={setPage} count={q.data.count} onRow={canManage ? setEditing : undefined} />}
    {editing && <FormModal cfg={cfg} initial={editing} branchId={branchId} onClose={() => setEditing(null)} onSave={(v) => save.mutate(v)} saving={save.isPending} />}
    <ConfirmDialog open={!!del} danger title="Delete record" message="This cannot be undone. Records referenced by transactions cannot be deleted." confirmLabel="Delete" onConfirm={() => remove.mutate(del.id)} onClose={() => setDel(null)} /></>
}

function FormModal({ cfg, initial, branchId, onClose, onSave, saving }: { cfg: ResourceConfig; initial: any; branchId: string | null; onClose: () => void; onSave: (v: any) => void; saving: boolean }) {
  const [v, setV] = useState<any>({ ...initial, ...(cfg.fields.some((f) => f.branch) && !initial.id ? { branch: branchId } : {}) })
  const [errors, setErrors] = useState<Record<string, string>>({})
  const submit = () => { const e: Record<string, string> = {}; cfg.fields.forEach((f) => { if (f.required && (v[f.name] === undefined || v[f.name] === '')) e[f.name] = 'Required' }); setErrors(e); if (!Object.keys(e).length) onSave(v) }
  return <Modal open title={initial.id ? 'Edit' : 'New'} onClose={onClose} footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button loading={saving} onClick={submit}>Save</Button></>}>
    <div className="space-y-3">{cfg.fields.filter((f) => !f.branch).map((f) => f.type === 'select' || f.optionsFrom ? <SelectField key={f.name} f={f} v={v[f.name]} onChange={(x) => setV({ ...v, [f.name]: x })} error={errors[f.name]} /> :
      f.type === 'checkbox' ? <label key={f.name} className="flex items-center gap-2 text-sm"><input type="checkbox" checked={!!v[f.name]} onChange={(e) => setV({ ...v, [f.name]: e.target.checked })} />{f.label}</label> :
      <Input key={f.name} label={f.label} type={f.type ?? 'text'} step={f.type === 'number' ? '0.01' : undefined} value={v[f.name] ?? ''} error={errors[f.name]} onChange={(e) => setV({ ...v, [f.name]: e.target.value })} />)}</div></Modal>
}
function SelectField({ f, v, onChange, error }: { f: Field; v: any; onChange: (x: string) => void; error?: string }) {
  const remote = useQuery({ queryKey: ['opts', f.optionsFrom], enabled: !!f.optionsFrom, queryFn: () => list<any>(f.optionsFrom!) })
  const opts = f.options ?? remote.data?.map((r: any) => ({ value: r.id, label: r[f.optionLabel ?? 'name'] })) ?? []
  return <label className="block text-sm"><span className="mb-1 block font-medium">{f.label}</span><select value={v ?? ''} onChange={(e) => onChange(e.target.value)} className="h-10 w-full rounded-xl border border-ink-200 bg-transparent px-3 dark:border-ink-700"><option value="">Select…</option>{opts.map((o: any) => <option key={o.value} value={o.value}>{o.label}</option>)}</select>{error && <span role="alert" className="text-xs text-danger">{error}</span>}</label>
}
