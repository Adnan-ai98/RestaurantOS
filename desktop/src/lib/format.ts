export const money = (v: string | number, currency = 'USD') =>
  new Intl.NumberFormat('en-US', { style: 'currency', currency }).format(Number(v))
export const mins = (iso: string, now = Date.now()) => Math.max(0, Math.floor((now - new Date(iso).getTime()) / 60000))
// Money math on the client is for display only; the server recomputes every total from its own prices.
export const cents = (v: string | number) => Math.round(Number(v) * 100)
