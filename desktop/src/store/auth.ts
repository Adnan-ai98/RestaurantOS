import { create } from 'zustand'; import { persist } from 'zustand/middleware'
export interface Session { token: string; user: { id: string; username: string }; organization: { id: string; name: string }; role: string
  permissions: string[]; all_branches: boolean; branches: { id: string; name: string }[]; must_change_password?: boolean }
interface AuthState { token: string | null; session: Session | null; branchId: string | null
  login: (s: Session) => void; logout: () => void; setBranch: (id: string) => void; can: (perm: string) => boolean }
// Only a token and display data are kept; permissions shown here are cosmetic. The server enforces every one of them.
export const useAuth = create<AuthState>()(persist((set, get) => ({
  token: null, session: null, branchId: null,
  login: (s) => set({ token: s.token, session: s, branchId: s.branches[0]?.id ?? null }),
  logout: () => set({ token: null, session: null, branchId: null }),
  setBranch: (id) => set({ branchId: id }),
  can: (perm) => !!get().session?.permissions.includes(perm),
}), { name: 'ros.auth' }))
