import { useState } from 'react'; import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { api, list } from '@/lib/api'; import { useAuth } from '@/store/auth'; import { toast } from '@/store/ui'; import { money } from '@/lib/format'
import { Button, Card, DataTable } from '@/ui'; import { ResourcePage } from './ResourcePage'; import { CONFIGS } from './configs'
export function EmployeesPage() {
  const { branchId, can } = useAuth(); const qc = useQueryClient(); const [tab, setTab] = useState('employees')
  const emps = useQuery({ queryKey: ['emps', branchId], queryFn: () => list<any>('/employees/', { branch: branchId }) })
  const activity = useQuery({ queryKey: ['activity'], queryFn: () => api<any[]>('/reports/employee-activity/'), enabled: tab === 'activity', retry: false })
  const clock = useMutation({ mutationFn: (v: any) => api('/attendance/clock/', { body: v }), onSuccess: () => { toast.ok('Recorded'); qc.invalidateQueries({ queryKey: ['/attendance/'] }) }, onError: (e: Error) => toast.err(e.message) })
  return <><div className="mb-4 flex flex-wrap gap-1">{['employees', 'shifts', 'attendance', 'activity'].map((k) => <Button key={k} size="sm" variant={tab === k ? 'primary' : 'secondary'} className="capitalize" onClick={() => setTab(k)}>{k}</Button>)}</div>
    {tab === 'attendance' && can('employees.manage') && <Card className="mb-4"><p className="mb-2 text-sm font-medium">Clock an employee in or out</p><div className="flex flex-wrap gap-2">{emps.data?.map((e: any) => <span key={e.id} className="flex gap-1"><Button size="sm" variant="secondary" onClick={() => clock.mutate({ employee: e.id, direction: 'in' })}>{e.name} in</Button><Button size="sm" variant="secondary" onClick={() => clock.mutate({ employee: e.id, direction: 'out' })}>out</Button></span>)}</div></Card>}
    {tab === 'activity' ? <DataTable columns={[{ key: 'created_by__username', header: 'Staff' }, { key: 'orders', header: 'Orders', align: 'right' }, { key: 'sales', header: 'Sales', align: 'right', render: (r) => money(r.sales) }]} rows={(activity.data ?? []).map((r, i) => ({ ...r, id: String(i) }))} /> : <ResourcePage cfg={CONFIGS[tab]} />}</>
}
