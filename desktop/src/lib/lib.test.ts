import { describe, it, expect, beforeEach } from 'vitest'
import { useCart } from '@/store/cart'; import { useAuth } from '@/store/auth'; import { visibleNav } from '@/lib/nav'; import { money, cents } from '@/lib/format'; import { loginSchema, setupSchema } from '@/features/auth/AuthPages'
describe('cart', () => {
  beforeEach(() => useCart.getState().clear())
  it('merges identical lines and totals with tax and discount', () => {
    const c = useCart.getState(); c.add({ menuItem: 'a', name: 'Burger', unitPrice: '10.00', modifiers: [] }); c.add({ menuItem: 'a', name: 'Burger', unitPrice: '10.00', modifiers: [] })
    expect(useCart.getState().lines).toHaveLength(1); expect(useCart.getState().subtotal()).toBe(20); c.setMeta({ discount: '5' }); expect(useCart.getState().total(0.1)).toBe(16.5) })
  it('removes a line when quantity reaches zero', () => { const c = useCart.getState(); c.add({ menuItem: 'a', name: 'X', unitPrice: '1', modifiers: [] }); const k = useCart.getState().lines[0].key; c.setQty(k, 0); expect(useCart.getState().lines).toHaveLength(0) })
  it('avoids float drift', () => { const c = useCart.getState(); c.add({ menuItem: 'a', name: 'X', unitPrice: '0.10', modifiers: [] }, 3); expect(useCart.getState().subtotal()).toBe(0.3); expect(cents('19.99')).toBe(1999) })
})
describe('permissions in navigation', () => {
  it('shows only permitted entries', () => { const can = (p: string) => ['pos.view', 'orders.view'].includes(p); expect(visibleNav(can).map((n) => n.to)).toEqual(['/pos', '/orders']) })
  it('can() reads session permissions', () => { useAuth.getState().login({ token: 't', user: { id: '1', username: 'u' }, organization: { id: 'o', name: 'O' }, role: 'cashier', permissions: ['pos.view'], all_branches: true, branches: [{ id: 'b', name: 'B' }] }); expect(useAuth.getState().can('pos.view')).toBe(true); expect(useAuth.getState().can('accounting.view')).toBe(false); useAuth.getState().logout(); expect(useAuth.getState().token).toBeNull() })
})
describe('forms and formatting', () => {
  it('validates login and setup', () => { expect(loginSchema.safeParse({ username: '', password: '' }).success).toBe(false); expect(setupSchema.safeParse({ organization: 'Cafe', branch_name: 'Main', username: 'owner', password: 'short' }).success).toBe(false); expect(setupSchema.safeParse({ organization: 'Cafe', branch_name: 'Main', username: 'owner', password: 'long-enough-pass' }).success).toBe(true) })
  it('formats money', () => expect(money('1234.5')).toBe('$1,234.50'))
})
