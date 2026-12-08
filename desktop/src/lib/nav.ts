export interface NavItem { to: string; label: string; icon: string; perm: string; group: string }
export const NAV: NavItem[] = [
  { to: '/pos', label: 'POS', icon: 'ShoppingCart', perm: 'pos.view', group: 'Operations' },
  { to: '/orders', label: 'Orders', icon: 'Receipt', perm: 'orders.view', group: 'Operations' },
  { to: '/tables', label: 'Tables', icon: 'LayoutGrid', perm: 'tables.view', group: 'Operations' },
  { to: '/kitchen', label: 'Kitchen', icon: 'ChefHat', perm: 'kitchen.view', group: 'Operations' },
  { to: '/delivery', label: 'Delivery', icon: 'Bike', perm: 'delivery.view', group: 'Operations' },
  { to: '/cash', label: 'Cash register', icon: 'Wallet', perm: 'cash.view', group: 'Operations' },
  { to: '/', label: 'Dashboard', icon: 'LayoutDashboard', perm: 'dashboard.view', group: 'Business' },
  { to: '/customers', label: 'Customers', icon: 'Users', perm: 'customers.view', group: 'Business' },
  { to: '/menu', label: 'Menu', icon: 'UtensilsCrossed', perm: 'menu.view', group: 'Catalog' },
  { to: '/inventory', label: 'Inventory', icon: 'Boxes', perm: 'inventory.view', group: 'Catalog' },
  { to: '/purchasing', label: 'Purchasing', icon: 'Truck', perm: 'purchasing.view', group: 'Catalog' },
  { to: '/employees', label: 'Employees', icon: 'UserCog', perm: 'employees.view', group: 'People' },
  { to: '/expenses', label: 'Expenses', icon: 'CreditCard', perm: 'expenses.view', group: 'Finance' },
  { to: '/accounting', label: 'Accounting', icon: 'BookOpen', perm: 'accounting.view', group: 'Finance' },
  { to: '/reports', label: 'Reports', icon: 'BarChart3', perm: 'reports.view', group: 'Finance' },
  { to: '/settings', label: 'Settings', icon: 'Settings', perm: 'settings.view', group: 'System' },
]
export const visibleNav = (can: (p: string) => boolean) => NAV.filter((n) => can(n.perm))
