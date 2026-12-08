import { ReactNode, ButtonHTMLAttributes, InputHTMLAttributes, forwardRef, useEffect } from 'react'
import { Loader2, X, Inbox, AlertTriangle } from 'lucide-react'
import { useToasts } from '@/store/ui'

const cx = (...c: (string | false | undefined)[]) => c.filter(Boolean).join(' ')

type BtnProps = ButtonHTMLAttributes<HTMLButtonElement> & { variant?: 'primary' | 'secondary' | 'ghost' | 'danger'; size?: 'sm' | 'md' | 'lg'; loading?: boolean }
export function Button({ variant = 'primary', size = 'md', loading, className, children, disabled, ...p }: BtnProps) {
  const v = { primary: 'bg-brand-500 text-white hover:bg-brand-600 shadow-card', secondary: 'bg-white text-ink-800 border border-ink-200 hover:bg-ink-100 dark:bg-ink-800 dark:text-ink-100 dark:border-ink-700 dark:hover:bg-ink-700',
    ghost: 'text-ink-500 hover:bg-ink-100 dark:hover:bg-ink-800', danger: 'bg-danger text-white hover:bg-red-700' }[variant]
  const s = { sm: 'h-8 px-3 text-sm', md: 'h-10 px-4 text-sm', lg: 'h-14 px-6 text-base' }[size]
  return <button className={cx('inline-flex items-center justify-center gap-2 rounded-xl font-medium disabled:opacity-50 disabled:pointer-events-none', v, s, className)} disabled={disabled || loading} {...p}>{loading && <Loader2 className="h-4 w-4 animate-spin" />}{children}</button>
}

export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement> & { label?: string; error?: string }>(({ label, error, className, id, ...p }, ref) => (
  <label className="block text-sm"><span className="mb-1 block font-medium text-ink-700 dark:text-ink-300">{label}</span>
    <input id={id} ref={ref} aria-invalid={!!error} className={cx('h-10 w-full rounded-xl border bg-white px-3 dark:bg-ink-900', error ? 'border-danger' : 'border-ink-200 dark:border-ink-700', className)} {...p} />
    {error && <span role="alert" className="mt-1 block text-xs text-danger">{error}</span>}</label>))
Input.displayName = 'Input'

export const Card = ({ children, className }: { children: ReactNode; className?: string }) =>
  <div className={cx('rounded-2xl border border-ink-100 bg-white p-5 shadow-card dark:border-ink-800 dark:bg-ink-900', className)}>{children}</div>

const tones = { ok: 'bg-green-100 text-green-800 dark:bg-green-900/40 dark:text-green-300', warn: 'bg-amber-100 text-amber-800 dark:bg-amber-900/40 dark:text-amber-300',
  danger: 'bg-red-100 text-red-800 dark:bg-red-900/40 dark:text-red-300', info: 'bg-blue-100 text-blue-800 dark:bg-blue-900/40 dark:text-blue-300', neutral: 'bg-ink-100 text-ink-700 dark:bg-ink-800 dark:text-ink-300' }
export const Badge = ({ tone = 'neutral', children }: { tone?: keyof typeof tones; children: ReactNode }) =>
  <span className={cx('inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium', tones[tone])}>{children}</span>

export function PageHeader({ title, description, actions, crumbs }: { title: string; description?: string; actions?: ReactNode; crumbs?: string[] }) {
  return <header className="mb-6 flex flex-wrap items-end justify-between gap-4">
    <div>{crumbs && <nav aria-label="Breadcrumb" className="mb-1 text-xs text-ink-500">{crumbs.join(' / ')}</nav>}
      <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>{description && <p className="mt-1 text-sm text-ink-500">{description}</p>}</div>
    <div className="flex items-center gap-2">{actions}</div></header>
}

export const StatCard = ({ label, value, hint, tone }: { label: string; value: ReactNode; hint?: string; tone?: 'ok' | 'danger' }) =>
  <Card><p className="text-xs font-medium uppercase tracking-wide text-ink-500">{label}</p><p className={cx('mt-2 text-3xl font-semibold tabular-nums', tone === 'ok' && 'text-ok', tone === 'danger' && 'text-danger')}>{value}</p>{hint && <p className="mt-1 text-xs text-ink-500">{hint}</p>}</Card>

export const Spinner = ({ label = 'Loading' }: { label?: string }) => <div role="status" className="flex items-center justify-center gap-2 p-10 text-ink-500"><Loader2 className="h-5 w-5 animate-spin" />{label}…</div>
export const Empty = ({ title, hint, action }: { title: string; hint?: string; action?: ReactNode }) =>
  <div className="flex flex-col items-center gap-2 p-12 text-center"><Inbox className="h-10 w-10 text-ink-300" /><p className="font-medium">{title}</p>{hint && <p className="text-sm text-ink-500">{hint}</p>}{action}</div>
export const ErrorState = ({ error, retry }: { error: unknown; retry?: () => void }) =>
  <div role="alert" className="flex flex-col items-center gap-2 p-10 text-center"><AlertTriangle className="h-8 w-8 text-danger" /><p className="font-medium">Something went wrong</p>
    <p className="text-sm text-ink-500">{(error as Error)?.message}</p>{retry && <Button variant="secondary" onClick={retry}>Try again</Button>}</div>

export function Modal({ open, title, onClose, children, footer, wide }: { open: boolean; title: string; onClose: () => void; children: ReactNode; footer?: ReactNode; wide?: boolean }) {
  useEffect(() => { if (!open) return; const h = (e: KeyboardEvent) => e.key === 'Escape' && onClose(); window.addEventListener('keydown', h); return () => window.removeEventListener('keydown', h) }, [open, onClose])
  if (!open) return null
  return <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" onMouseDown={onClose}>
    <div role="dialog" aria-modal="true" aria-label={title} onMouseDown={(e) => e.stopPropagation()} className={cx('max-h-[90vh] w-full overflow-auto rounded-2xl bg-white shadow-pop dark:bg-ink-900', wide ? 'max-w-3xl' : 'max-w-md')}>
      <div className="flex items-center justify-between border-b border-ink-100 p-4 dark:border-ink-800"><h2 className="font-semibold">{title}</h2><Button variant="ghost" size="sm" onClick={onClose} aria-label="Close"><X className="h-4 w-4" /></Button></div>
      <div className="p-4">{children}</div>{footer && <div className="flex justify-end gap-2 border-t border-ink-100 p-4 dark:border-ink-800">{footer}</div>}</div></div>
}
export const ConfirmDialog = ({ open, title, message, confirmLabel = 'Confirm', danger, onConfirm, onClose }: { open: boolean; title: string; message: string; confirmLabel?: string; danger?: boolean; onConfirm: () => void; onClose: () => void }) =>
  <Modal open={open} title={title} onClose={onClose} footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button variant={danger ? 'danger' : 'primary'} onClick={() => { onConfirm(); onClose() }}>{confirmLabel}</Button></>}><p className="text-sm">{message}</p></Modal>

export function Toaster() {
  const { toasts, dismiss } = useToasts()
  return <div aria-live="polite" className="fixed bottom-4 right-4 z-[60] flex flex-col gap-2">{toasts.map((t) =>
    <div key={t.id} onClick={() => dismiss(t.id)} className={cx('cursor-pointer rounded-xl px-4 py-3 text-sm text-white shadow-pop', t.kind === 'ok' ? 'bg-ok' : t.kind === 'err' ? 'bg-danger' : 'bg-info')}>{t.text}</div>)}</div>
}

export interface Column<T> { key: string; header: string; render?: (row: T) => ReactNode; align?: 'right' }
export function DataTable<T extends { id?: string }>({ columns, rows, page, onPage, count, pageSize = 50, onRow }: { columns: Column<T>[]; rows: T[]; page?: number; onPage?: (p: number) => void; count?: number; pageSize?: number; onRow?: (r: T) => void }) {
  const pages = count ? Math.ceil(count / pageSize) : 1
  return <div className="overflow-hidden rounded-2xl border border-ink-100 bg-white shadow-card dark:border-ink-800 dark:bg-ink-900">
    <div className="overflow-x-auto"><table className="w-full text-sm"><thead className="bg-ink-50 text-left text-xs uppercase tracking-wide text-ink-500 dark:bg-ink-800/60"><tr>
      {columns.map((c) => <th key={c.key} className={cx('px-4 py-3 font-medium', c.align === 'right' && 'text-right')}>{c.header}</th>)}</tr></thead>
      <tbody className="divide-y divide-ink-100 dark:divide-ink-800">{rows.map((r, i) => <tr key={r.id ?? i} onClick={() => onRow?.(r)} className={cx(onRow && 'cursor-pointer hover:bg-ink-50 dark:hover:bg-ink-800/50')}>
        {columns.map((c) => <td key={c.key} className={cx('px-4 py-3 tabular-nums', c.align === 'right' && 'text-right')}>{c.render ? c.render(r) : String((r as any)[c.key] ?? '')}</td>)}</tr>)}</tbody></table></div>
    {onPage && pages > 1 && <div className="flex items-center justify-between border-t border-ink-100 p-3 text-sm dark:border-ink-800"><span className="text-ink-500">Page {page} of {pages}</span>
      <div className="flex gap-2"><Button size="sm" variant="secondary" disabled={(page ?? 1) <= 1} onClick={() => onPage((page ?? 1) - 1)}>Previous</Button><Button size="sm" variant="secondary" disabled={(page ?? 1) >= pages} onClick={() => onPage((page ?? 1) + 1)}>Next</Button></div></div>}</div>
}
export { cx }
