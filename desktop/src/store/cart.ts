import { create } from 'zustand'
import { cents } from '@/lib/format'
export interface CartLine { key: string; menuItem: string; name: string; unitPrice: string; quantity: number; variant?: string; modifiers: string[]; note?: string }
export type OrderType = 'dine_in' | 'takeaway' | 'delivery' | 'counter'
interface Cart { lines: CartLine[]; orderType: OrderType; table: string | null; customer: string | null; discount: string; notes: string
  add: (l: Omit<CartLine, 'key' | 'quantity'>, qty?: number) => void; setQty: (key: string, q: number) => void; remove: (key: string) => void
  setMeta: (p: Partial<Pick<Cart, 'orderType' | 'table' | 'customer' | 'discount' | 'notes'>>) => void; clear: () => void
  subtotal: () => number; tax: (rate: number) => number; total: (rate: number) => number }
const keyOf = (l: Omit<CartLine, 'key' | 'quantity'>) => [l.menuItem, l.variant ?? '', [...l.modifiers].sort().join(','), l.note ?? ''].join('|')
export const useCart = create<Cart>((set, get) => ({
  lines: [], orderType: 'dine_in', table: null, customer: null, discount: '0', notes: '',
  add: (l, qty = 1) => set((s) => { const key = keyOf(l); const ex = s.lines.find((x) => x.key === key)
    return { lines: ex ? s.lines.map((x) => (x.key === key ? { ...x, quantity: x.quantity + qty } : x)) : [...s.lines, { ...l, key, quantity: qty }] } }),
  setQty: (key, q) => set((s) => ({ lines: q <= 0 ? s.lines.filter((x) => x.key !== key) : s.lines.map((x) => (x.key === key ? { ...x, quantity: q } : x)) })),
  remove: (key) => set((s) => ({ lines: s.lines.filter((x) => x.key !== key) })),
  setMeta: (p) => set(p), clear: () => set({ lines: [], table: null, customer: null, discount: '0', notes: '' }),
  subtotal: () => get().lines.reduce((a, l) => a + cents(l.unitPrice) * l.quantity, 0) / 100,
  tax: (rate) => Math.round(Math.max(get().subtotal() - Number(get().discount || 0), 0) * rate * 100) / 100,
  total: (rate) => Math.round((Math.max(get().subtotal() - Number(get().discount || 0), 0) + get().tax(rate)) * 100) / 100,
}))
