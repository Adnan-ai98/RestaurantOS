import { useMemo, useState, useEffect } from 'react'; import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Search, Minus, Plus, Trash2, PauseCircle, CreditCard, Banknote } from 'lucide-react'
import { api, list, uid } from '@/lib/api'; import { money } from '@/lib/format'; import { useAuth } from '@/store/auth'; import { useCart, OrderType } from '@/store/cart'; import { toast } from '@/store/ui'
import { Button, Card, Input, Modal, Spinner, Empty, Badge, cx } from '@/ui'

interface Item { id: string; name: string; category: string; price: string; available: boolean; variants: { id: string; name: string; price_delta: string }[]; modifier_groups: { id: string; name: string; min: number; max: number; modifiers: { id: string; name: string; price_delta: string }[] }[] }
const TYPES: [OrderType, string][] = [['dine_in', 'Dine-in'], ['takeaway', 'Takeaway'], ['delivery', 'Delivery'], ['counter', 'Counter']]

export function PosPage() {
  const { branchId, can } = useAuth(); const cart = useCart(); const qc = useQueryClient()
  const [cat, setCat] = useState('all'); const [search, setSearch] = useState(''); const [picking, setPicking] = useState<Item | null>(null); const [paying, setPaying] = useState<string | null>(null)
  const terminal = localStorage.getItem('ros.terminal')
  const menu = useQuery({ queryKey: ['pos-menu', branchId], enabled: !!branchId, queryFn: async () => {
    try { const snap = terminal ? await api('/sync/bootstrap/', { params: { terminal } }) : null; if (snap) { window.ros?.cacheMenu(snap); return snap } } catch { /* offline */ }
    const cached = await window.ros?.getCachedMenu(); if (cached) return cached; throw new Error('No menu available. Connect to the server once to download it.') } })
  const tables = useQuery({ queryKey: ['tables', branchId], queryFn: () => list<any>('/tables/', { branch: branchId }), enabled: cart.orderType === 'dine_in' })
  const rate = Number(menu.data?.branch.tax_rate ?? 0)
  // Barcode scanners act as keyboards: fast digit/letter bursts ending in Enter. Match against SKU.
  useEffect(() => { let buf = ''; let last = 0
    const h = (e: KeyboardEvent) => { if ((e.target as HTMLElement)?.tagName === 'INPUT') return; const now = Date.now(); if (now - last > 80) buf = ''; last = now
      if (e.key === 'Enter' && buf.length >= 3) { const it = menu.data?.items.find((i: any) => i.sku === buf); if (it && it.available && !it.variants.length && !it.modifier_groups.length) cart.add({ menuItem: it.id, name: it.name, unitPrice: it.price, modifiers: [] }); else if (it) setPicking(it); else toast.err(`Unknown barcode ${buf}`); buf = '' } else if (e.key.length === 1) buf += e.key }
    window.addEventListener('keydown', h); return () => window.removeEventListener('keydown', h) }, [menu.data, cart])
  useEffect(() => { window.ros?.updateCustomerDisplay?.({ lines: cart.lines.map((l) => ({ name: l.name, quantity: l.quantity, price: l.unitPrice })), subtotal: cart.subtotal(), tax: cart.tax(rate), total: cart.total(rate) }) }, [cart.lines, cart.discount, rate])
  const items: Item[] = useMemo(() => (menu.data?.items ?? []).filter((i: Item) => i.available && (cat === 'all' || i.category === cat) && i.name.toLowerCase().includes(search.toLowerCase())), [menu.data, cat, search])

  const submit = useMutation({ mutationFn: async (payNow: boolean) => {
    const id = uid(); const body = { id, branch: branchId, order_type: cart.orderType, table: cart.table, customer: cart.customer, notes: cart.notes, discount: cart.discount,
      items: cart.lines.map((l) => ({ menu_item: l.menuItem, variant: l.variant, modifiers: l.modifiers, quantity: l.quantity, note: l.note })) }
    if (window.ros) { await window.ros.createOrder(id, { ...body, client_total: cart.total(rate).toFixed(2) }); return { id, offline: true } }
    return { id, ...(await api('/orders/', { body })), offline: false } }, onSuccess: (r) => { cart.clear(); qc.invalidateQueries({ queryKey: ['tables'] }); toast.ok(r.offline ? 'Order saved on this terminal and queued for sync' : 'Order created') }, onError: (e: Error) => toast.err(e.message) })

  if (menu.isLoading) return <Spinner label="Loading menu" />
  if (menu.error) return <Empty title="Menu unavailable" hint={(menu.error as Error).message} />
  return <div className="-m-6 grid h-[calc(100vh-3.5rem)] grid-cols-[1fr_400px]">
    <section className="flex min-w-0 flex-col p-5"><div className="mb-4 flex gap-3"><div className="relative flex-1"><Search className="absolute left-3 top-3 h-4 w-4 text-ink-500" /><input aria-label="Search menu" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search items…" className="h-10 w-full rounded-xl border border-ink-200 bg-white pl-9 dark:border-ink-700 dark:bg-ink-900" /></div></div>
      <div className="mb-4 flex gap-2 overflow-x-auto">{[{ id: 'all', name: 'All' }, ...menu.data.categories].map((c: any) => <button key={c.id} onClick={() => setCat(c.id)} className={cx('h-12 shrink-0 rounded-xl px-5 text-sm font-medium', cat === c.id ? 'bg-brand-500 text-white' : 'bg-white dark:bg-ink-800')}>{c.name}</button>)}</div>
      <div className="grid flex-1 auto-rows-min grid-cols-2 gap-3 overflow-y-auto xl:grid-cols-4">{items.map((i) => <button key={i.id} onClick={() => (i.variants.length || i.modifier_groups.length ? setPicking(i) : cart.add({ menuItem: i.id, name: i.name, unitPrice: i.price, modifiers: [] }))}
        className="rounded-2xl border border-ink-100 bg-white p-4 text-left shadow-card transition hover:-translate-y-0.5 hover:border-brand-400 active:scale-[.98] dark:border-ink-800 dark:bg-ink-900"><div className="mb-3 flex h-20 items-center justify-center rounded-xl bg-brand-50 text-3xl dark:bg-ink-800">🍽️</div><p className="font-medium">{i.name}</p><p className="text-sm text-brand-600">{money(i.price)}</p></button>)}
        {!items.length && <div className="col-span-full"><Empty title="No items match" /></div>}</div></section>
    <aside className="flex flex-col border-l border-ink-100 bg-white p-4 dark:border-ink-800 dark:bg-ink-900"><div className="mb-3 grid grid-cols-4 gap-1 rounded-xl bg-ink-100 p-1 dark:bg-ink-800">{TYPES.map(([k, l]) => <button key={k} onClick={() => cart.setMeta({ orderType: k })} className={cx('rounded-lg py-2 text-xs font-medium', cart.orderType === k && 'bg-white shadow-card dark:bg-ink-700')}>{l}</button>)}</div>
      {cart.orderType === 'dine_in' && <select aria-label="Table" value={cart.table ?? ''} onChange={(e) => cart.setMeta({ table: e.target.value || null })} className="mb-3 h-10 rounded-xl border border-ink-200 bg-transparent px-3 text-sm dark:border-ink-700"><option value="">Select table…</option>{tables.data?.filter((t: any) => t.status === 'available').map((t: any) => <option key={t.id} value={t.id}>{t.label} ({t.capacity} seats)</option>)}</select>}
      <div className="flex-1 space-y-2 overflow-y-auto">{cart.lines.map((l) => <div key={l.key} className="flex items-center gap-2 rounded-xl border border-ink-100 p-2 dark:border-ink-800"><div className="min-w-0 flex-1"><p className="truncate text-sm font-medium">{l.name}</p><p className="text-xs text-ink-500">{money(l.unitPrice)}</p></div>
        <Button size="sm" variant="secondary" aria-label="Decrease" onClick={() => cart.setQty(l.key, l.quantity - 1)}><Minus className="h-3 w-3" /></Button><span className="w-6 text-center tabular-nums">{l.quantity}</span><Button size="sm" variant="secondary" aria-label="Increase" onClick={() => cart.setQty(l.key, l.quantity + 1)}><Plus className="h-3 w-3" /></Button><Button size="sm" variant="ghost" aria-label="Remove" onClick={() => cart.remove(l.key)}><Trash2 className="h-3 w-3" /></Button></div>)}
        {!cart.lines.length && <Empty title="Cart is empty" hint="Tap an item to add it" />}</div>
      <div className="mt-3 space-y-1 border-t border-ink-100 pt-3 text-sm dark:border-ink-800"><div className="flex justify-between"><span>Subtotal</span><span>{money(cart.subtotal())}</span></div>
        {can('orders.discount') && <label className="flex items-center justify-between"><span>Discount</span><input aria-label="Discount" type="number" min="0" step="0.01" value={cart.discount} onChange={(e) => cart.setMeta({ discount: e.target.value })} className="h-8 w-24 rounded-lg border border-ink-200 bg-transparent px-2 text-right dark:border-ink-700" /></label>}
        <div className="flex justify-between"><span>Tax ({(rate * 100).toFixed(1)}%)</span><span>{money(cart.tax(rate))}</span></div><div className="flex justify-between text-lg font-semibold"><span>Total</span><span>{money(cart.total(rate))}</span></div></div>
      <div className="mt-3 grid grid-cols-2 gap-2"><Button variant="secondary" size="lg" disabled={!cart.lines.length} onClick={() => submit.mutate(false)}><PauseCircle className="h-5 w-5" />Hold / Send</Button><Button size="lg" disabled={!cart.lines.length || (cart.orderType === 'dine_in' && !cart.table)} loading={submit.isPending} onClick={() => submit.mutate(true)}><Banknote className="h-5 w-5" />Place order</Button></div></aside>
    <ItemPicker item={picking} onClose={() => setPicking(null)} onAdd={(l) => { cart.add(l); setPicking(null) }} />
    <Modal open={!!paying} title="Payment" onClose={() => setPaying(null)}><p className="text-sm">Use the Orders screen to take payment for an order.</p></Modal></div>
}

function ItemPicker({ item, onClose, onAdd }: { item: Item | null; onClose: () => void; onAdd: (l: any) => void }) {
  const [variant, setVariant] = useState<string>(''); const [mods, setMods] = useState<string[]>([]); useEffect(() => { setVariant(item?.variants[0]?.id ?? ''); setMods([]) }, [item])
  if (!item) return null
  const v = item.variants.find((x) => x.id === variant); const all = item.modifier_groups.flatMap((g) => g.modifiers); const chosen = all.filter((m) => mods.includes(m.id))
  const price = Number(item.price) + Number(v?.price_delta ?? 0) + chosen.reduce((a, m) => a + Number(m.price_delta), 0)
  const errs = item.modifier_groups.filter((g) => { const n = g.modifiers.filter((m) => mods.includes(m.id)).length; return n < g.min || n > g.max })
  return <Modal open title={item.name} onClose={onClose} footer={<Button disabled={errs.length > 0} onClick={() => onAdd({ menuItem: item.id, name: item.name + (v ? ` (${v.name})` : ''), unitPrice: price.toFixed(2), variant: variant || undefined, modifiers: mods })}>Add · {money(price)}</Button>}>
    {item.variants.length > 0 && <div className="mb-4"><p className="mb-2 text-sm font-medium">Size</p><div className="flex flex-wrap gap-2">{item.variants.map((x) => <Button key={x.id} variant={variant === x.id ? 'primary' : 'secondary'} onClick={() => setVariant(x.id)}>{x.name}</Button>)}</div></div>}
    {item.modifier_groups.map((g) => <div key={g.id} className="mb-4"><p className="mb-2 text-sm font-medium">{g.name} {g.min > 0 && <Badge tone="warn">required</Badge>} <span className="text-xs text-ink-500">choose {g.min}–{g.max}</span></p>
      <div className="flex flex-wrap gap-2">{g.modifiers.map((m) => <Button key={m.id} variant={mods.includes(m.id) ? 'primary' : 'secondary'} onClick={() => setMods((cur) => cur.includes(m.id) ? cur.filter((x) => x !== m.id) : g.max === 1 ? [...cur.filter((x) => !g.modifiers.some((gm) => gm.id === x)), m.id] : [...cur, m.id])}>{m.name}{Number(m.price_delta) ? ` +${money(m.price_delta)}` : ''}</Button>)}</div></div>)}</Modal>
}
