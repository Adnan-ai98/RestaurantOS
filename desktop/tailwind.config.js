// Design tokens: warm "ember" primary on neutral ink surfaces; semantic colors for status.
module.exports = {
  content: ['./index.html', './src/**/*.{ts,tsx}'], darkMode: 'class',
  theme: { extend: {
    colors: { brand: { 50: '#fff5ed', 100: '#ffe6d1', 400: '#ff8a3d', 500: '#f97316', 600: '#ea580c', 700: '#c2410c' },
      ink: { 50: '#f7f7f8', 100: '#eeeff1', 200: '#dcdee2', 300: '#b9bcc4', 500: '#6b7080', 700: '#2a2e38', 800: '#1b1e26', 900: '#12141a', 950: '#0b0c10' },
      ok: '#16a34a', warn: '#d97706', danger: '#dc2626', info: '#2563eb' },
    fontFamily: { sans: ['Inter', 'Segoe UI', 'system-ui', 'sans-serif'] },
    borderRadius: { xl: '14px', '2xl': '20px' },
    boxShadow: { card: '0 1px 2px rgba(0,0,0,.06), 0 4px 14px rgba(0,0,0,.05)', pop: '0 12px 40px rgba(0,0,0,.25)' } } },
  plugins: [] }
