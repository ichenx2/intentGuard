/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['"Noto Sans TC"', 'system-ui', '-apple-system', '"PingFang TC"', '"Microsoft JhengHei"', 'sans-serif'],
      },
      colors: {
        bank: { navy: '#0B2545', teal: '#13A89E' },
        allow: '#16A34A',
        review: '#D97706',
        block: '#DC2626',
      },
      keyframes: {
        'step-in': {
          '0%': { opacity: '0', transform: 'translateY(8px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
        'slide-up': {
          '0%': { transform: 'translateY(100%)' },
          '100%': { transform: 'translateY(0)' },
        },
      },
      animation: {
        'step-in': 'step-in 300ms ease-out both',
        'slide-up': 'slide-up 300ms ease-out both',
      },
    },
  },
  plugins: [],
}
