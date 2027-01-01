/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['Poppins', 'ui-sans-serif', 'system-ui', 'sans-serif'],
      },
      colors: {
        navy: { 900: '#0b1f33', 800: '#10283f', 700: '#173652', 600: '#20496b' },
        brand: { 50: '#eaf6fb', 100: '#cfeaf5', 500: '#1a8fb8', 600: '#1479a0', 700: '#0f6283' },
      },
      boxShadow: {
        card: '0 1px 3px rgba(16,40,63,0.06), 0 8px 24px rgba(16,40,63,0.06)',
      },
    },
  },
  plugins: [],
}
