import { useState } from 'react'; import { useQuery } from '@tanstack/react-query'
import { ResponsiveContainer, AreaChart, Area, XAxis, YAxis, Tooltip, BarChart, Bar, PieChart, Pie, Cell } from 'recharts'
import { api } from '@/lib/api'; import { money } from '@/lib/format'; import { useAuth } from '@/store/auth'
import { PageHeader, StatCard, Card, Spinner, ErrorState, Empty, Badge, Button } from '@/ui'
const COLORS = ['#f97316', '#2563eb', '#16a34a', '#d97706', '#7c3aed']
const RANGES = [['today', 'Today'], ['yesterday', 'Yesterday'], ['7d', 'Last 7 days'], ['30d', 'Last 30 days']]
export function DashboardPage() {
  const [range, setRange] = useState('today'); const branch = useAuth((s) => s.branchId)
  const q = useQuery({ queryKey: ['dashboard', range, branch], queryFn: () => api('/reports/dashboard/', { params: { range, branch } }), refetchInterval: 60000 })
  const d = q.data
  return <><PageHeader title="Dashboard" description="Live figures computed from posted orders, payments and the ledger." actions={RANGES.map(([k, l]) => <Button key={k} size="sm" variant={range === k ? 'primary' : 'secondary'} onClick={() => setRange(k)}>{l}</Button>)} />
    {q.isLoading ? <Spinner /> : q.error ? <ErrorState error={q.error} retry={() => q.refetch()} /> : d && <div className="space-y-6">
      <div className="grid grid-cols-2 gap-4 xl:grid-cols-4"><StatCard label="Total sales" value={money(d.total_sales)} /><StatCard label="Net revenue" value={money(d.net_revenue)} /><StatCard label="Gross profit" value={money(d.gross_profit)} tone="ok" />
        <StatCard label="Orders" value={d.orders} hint={`Avg ${money(d.avg_order_value)}`} /><StatCard label="Expenses" value={money(d.expenses)} /><StatCard label="Food cost" value={money(d.food_cost)} hint={`${d.food_cost_pct}% of revenue`} /></div>
      <div className="grid gap-4 xl:grid-cols-3"><Card className="xl:col-span-2"><h3 className="mb-3 font-semibold">Revenue trend</h3>{d.revenue_trend.length ? <ResponsiveContainer width="100%" height={260}><AreaChart data={d.revenue_trend}><XAxis dataKey="created_at__date" /><YAxis /><Tooltip /><Area dataKey="total" stroke="#f97316" fill="#fed7aa" /></AreaChart></ResponsiveContainer> : <Empty title="No sales in this range" />}</Card>
        <Card><h3 className="mb-3 font-semibold">Payment methods</h3>{d.payment_breakdown.length ? <ResponsiveContainer width="100%" height={260}><PieChart><Pie data={d.payment_breakdown} dataKey="total" nameKey="method" innerRadius={55}>{d.payment_breakdown.map((_: any, i: number) => <Cell key={i} fill={COLORS[i % 5]} />)}</Pie><Tooltip /></PieChart></ResponsiveContainer> : <Empty title="No payments" />}</Card></div>
      <div className="grid gap-4 xl:grid-cols-3"><Card><h3 className="mb-3 font-semibold">Top sellers</h3>{d.top_items.map((t: any) => <div key={t.name} className="flex justify-between border-b border-ink-100 py-2 text-sm last:border-0 dark:border-ink-800"><span>{t.name}</span><span className="tabular-nums">{t.qty} · {money(t.sales)}</span></div>)}{!d.top_items.length && <Empty title="Nothing sold yet" />}</Card>
        <Card><h3 className="mb-3 font-semibold">Branch comparison</h3><ResponsiveContainer width="100%" height={200}><BarChart data={d.branch_comparison}><XAxis dataKey="branch__name" /><YAxis /><Tooltip /><Bar dataKey="total" fill="#2563eb" radius={[6, 6, 0, 0]} /></BarChart></ResponsiveContainer></Card>
        <Card><h3 className="mb-3 font-semibold">Low stock</h3>{d.low_stock.length ? d.low_stock.map((l: any, i: number) => <div key={i} className="flex justify-between py-1 text-sm"><span>{l.ingredient}</span><Badge tone="warn">{l.available}</Badge></div>) : <p className="text-sm text-ink-500">All ingredients are above minimum.</p>}</Card></div>
      <Card><h3 className="mb-3 font-semibold">Recent transactions</h3>{d.recent.map((r: any) => <div key={r.number} className="flex justify-between border-b border-ink-100 py-2 text-sm last:border-0 dark:border-ink-800"><span>{r.number}</span><Badge>{r.status}</Badge><span className="tabular-nums">{money(r.total)}</span></div>)}</Card></div>}</>
}
