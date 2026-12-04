/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['"PingFang TC"', '"Noto Sans TC"', 'system-ui', 'sans-serif'],
      },
      colors: {
        stage: { bg: '#F5F5F7' },
        card: { bg: '#FFFFFF' },
        ink: { 900: '#1D1D1F', 600: '#6E6E73', 400: '#A1A1A6' },
        line: '#E5E5EA',
        // 全站唯一強調色
        accent: { DEFAULT: '#0071E3', soft: '#E8F1FC' },
        // 安心銀行：白底＋藍色品牌字
        bank: { navy: '#0071E3', teal: '#0071E3', tealDark: '#0071E3' },
        // AI 助理 App：黑白灰（類 iMessage）
        agent: { DEFAULT: '#1D1D1F', soft: '#F2F2F7', bubble: '#E9E9EB' },
        // 狀態色（不使用綠色）：放行＝藍＋勾；多問／轉人工＝橘；攔阻＝紅
        allow: { DEFAULT: '#0071E3', soft: '#E8F1FC', deep: '#0071E3' },
        review: { DEFAULT: '#C25E00', soft: '#FFF4E5', deep: '#C25E00' },
        block: { DEFAULT: '#D70015', soft: '#FFEBEE', deep: '#D70015' },
        inject: { bg: '#FFD60A', text: '#1D1D1F' },
      },
      // 間距 token：4 的倍數（4、8、12、16、24、32、48 已在 Tailwind 預設刻度內：1、2、3、4、6、8、12）
      spacing: { stage: '48px', margin: '32px' },
      borderRadius: { card: '20px', chip: '999px', btn: '12px', sheet: '24px' },
      boxShadow: { card: '0 1px 3px rgba(0,0,0,0.06)' },
      fontSize: {
        narration: ['26px', { lineHeight: '1.5', fontWeight: '600' }],
        'card-title': ['22px', { fontWeight: '600' }],
        'card-body': ['18px', { fontWeight: '400' }],
        tag: ['15px', { fontWeight: '500' }],
        'big-number': ['72px', { fontWeight: '600' }],
        'summary': ['20px', { fontWeight: '400' }],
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
        'step-in': 'step-in 250ms ease-out both',
        'slide-up': 'slide-up 300ms ease-out both',
      },
    },
  },
  plugins: [],
}
