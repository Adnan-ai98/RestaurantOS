import { useEffect } from 'react'
import { useForm } from 'react-hook-form'; import { zodResolver } from '@hookform/resolvers/zod'; import { z } from 'zod'
import { useNavigate } from 'react-router-dom'; import { useQuery } from '@tanstack/react-query'
import { Flame } from 'lucide-react'
import { api, ApiError } from '@/lib/api'; import { useAuth } from '@/store/auth'; import { toast } from '@/store/ui'
import { Button, Card, Input, Spinner } from '@/ui'

export const loginSchema = z.object({ username: z.string().min(1, 'Username is required'), password: z.string().min(1, 'Password is required') })
export const setupSchema = z.object({ organization: z.string().min(2), branch_name: z.string().min(2), username: z.string().min(3), password: z.string().min(10, 'Use at least 10 characters') })

const Shell = ({ children }: { children: React.ReactNode }) => <div className="flex min-h-screen items-center justify-center bg-ink-950 p-6"><Card className="w-full max-w-md"><div className="mb-6 flex items-center gap-2 text-xl font-semibold"><Flame className="text-brand-500" />RestaurantOS</div>{children}</Card></div>

export function LoginPage() {
  const nav = useNavigate(); const login = useAuth((s) => s.login)
  const status = useQuery({ queryKey: ['setup-status'], queryFn: () => api<{ needs_setup: boolean }>('/auth/setup-status/'), retry: false })
  const { register, handleSubmit, formState: { errors, isSubmitting }, setError } = useForm({ resolver: zodResolver(loginSchema) })
  useEffect(() => { if (status.data?.needs_setup) nav('/setup', { replace: true }) }, [status.data, nav])
  if (status.isLoading) return <Shell><Spinner /></Shell>
  const onSubmit = handleSubmit(async (v) => { try { const s = await api('/auth/login/', { body: v }); login(s); nav('/') } catch (e) { setError('password', { message: e instanceof ApiError ? e.message : 'Cannot reach the restaurant server' }) } })
  return <Shell><form onSubmit={onSubmit} className="space-y-4"><Input label="Username" autoFocus {...register('username')} error={errors.username?.message} /><Input label="Password" type="password" {...register('password')} error={errors.password?.message} /><Button type="submit" loading={isSubmitting} className="w-full">Sign in</Button></form></Shell>
}

export function SetupPage() {
  const nav = useNavigate(); const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm({ resolver: zodResolver(setupSchema) })
  const onSubmit = handleSubmit(async (v) => { try { await api('/auth/setup/', { body: v }); toast.ok('Owner account created. Sign in to continue.'); nav('/login') } catch (e) { toast.err((e as Error).message) } })
  return <Shell><h1 className="mb-1 text-lg font-semibold">First-run setup</h1><p className="mb-4 text-sm text-ink-500">Create the owner account. There are no default credentials.</p>
    <form onSubmit={onSubmit} className="space-y-3"><Input label="Restaurant name" {...register('organization')} error={errors.organization?.message} /><Input label="First branch" {...register('branch_name')} error={errors.branch_name?.message} />
      <Input label="Owner username" {...register('username')} error={errors.username?.message} /><Input label="Password" type="password" {...register('password')} error={errors.password?.message} /><Button type="submit" loading={isSubmitting} className="w-full">Create owner account</Button></form></Shell>
}
