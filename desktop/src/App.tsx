import { HashRouter, Routes, Route } from 'react-router-dom'
import { Layout, Guard } from '@/Layout'
import { LoginPage, SetupPage } from '@/features/auth/AuthPages'
import { DashboardPage } from '@/features/dashboard/DashboardPage'
import { PosPage } from '@/features/pos/PosPage'
import { KitchenPage } from '@/features/kitchen/KitchenPage'
import { TablesPage } from '@/features/tables/TablesPage'
import { InventoryPage } from '@/features/inventory/InventoryPage'
import { AccountingPage } from '@/features/accounting/AccountingPage'
import { ResourcePage } from '@/features/resources/ResourcePage'
import { CONFIGS } from '@/features/resources/configs'
import { OrdersPage, CashPage, DeliveryPage, PurchasingPage, ReportsPage, SettingsPage } from '@/features/resources/Pages'
import { EmployeesPage } from '@/features/resources/EmployeesPage'
import { ErrorBoundary } from '@/ui/ErrorBoundary'
import { Toaster } from '@/ui'

const G = (perm: string, el: JSX.Element) => <Guard perm={perm}>{el}</Guard>
export default function App() {
  return <HashRouter><ErrorBoundary><Routes>
    <Route path="/login" element={<LoginPage />} /><Route path="/setup" element={<SetupPage />} />
    <Route element={<Layout />}>
      <Route index element={G('dashboard.view', <DashboardPage />)} /><Route path="pos" element={G('pos.view', <PosPage />)} />
      <Route path="orders" element={G('orders.view', <OrdersPage />)} /><Route path="tables" element={G('tables.view', <TablesPage />)} />
      <Route path="kitchen" element={G('kitchen.view', <KitchenPage />)} /><Route path="delivery" element={G('delivery.view', <DeliveryPage />)} />
      <Route path="cash" element={G('cash.view', <CashPage />)} /><Route path="customers" element={G('customers.view', <ResourcePage cfg={CONFIGS.customers} />)} />
      <Route path="menu" element={G('menu.view', <ResourcePage cfg={CONFIGS.menu} />)} /><Route path="inventory" element={G('inventory.view', <InventoryPage />)} />
      <Route path="purchasing" element={G('purchasing.view', <PurchasingPage />)} /><Route path="employees" element={G('employees.view', <EmployeesPage />)} />
      <Route path="expenses" element={G('expenses.view', <ResourcePage cfg={CONFIGS.expenses} />)} /><Route path="accounting" element={G('accounting.view', <AccountingPage />)} />
      <Route path="reports" element={G('reports.view', <ReportsPage />)} /><Route path="settings" element={G('settings.view', <SettingsPage />)} />
    </Route></Routes></ErrorBoundary><Toaster /></HashRouter>
}
