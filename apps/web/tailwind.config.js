/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      fontFamily: {
        sans: ['"Inter"', '"Cairo"', 'system-ui', '-apple-system', '"Segoe UI"', 'Roboto', 'sans-serif'],
        arabic: ['"Cairo"', 'system-ui', '-apple-system', '"Segoe UI"', 'Roboto', 'sans-serif'],
      },
      colors: {
        nexus: {
          bg: '#080D18',
          sidebar: '#0C1423',
          card: '#111C2E',
          cardHover: '#14233A',
          border: '#1E2A3E',
          borderSoft: '#2A374C',
          text: '#F8FAFC',
          textMuted: '#94A3B8',
          textDim: '#64748B',
        },
        brand: {
          primary: '#3B82F6',
          primaryHover: '#2563EB',
          purple: '#A78BFA',
          purpleDark: '#7E69AE',
        },
        status: {
          critical: '#F43F5E',
          warning: '#F59E0B',
          success: '#10B981',
          info: '#0EA5E9',
          pending: '#CBD5E1',
        },
        glow: {
          blue: 'rgba(59, 130, 246, 0.15)',
          purple: 'rgba(167, 139, 250, 0.15)',
          red: 'rgba(244, 63, 94, 0.15)',
          green: 'rgba(16, 185, 129, 0.15)',
        },
      },
      boxShadow: {
        'glow-blue': '0 0 24px rgba(59, 130, 246, 0.12), 0 4px 12px rgba(0, 0, 0, 0.3)',
        'glow-purple': '0 0 24px rgba(167, 139, 250, 0.12), 0 4px 12px rgba(0, 0, 0, 0.3)',
        'glow-red': '0 0 24px rgba(244, 63, 94, 0.12), 0 4px 12px rgba(0, 0, 0, 0.3)',
        'glow-green': '0 0 24px rgba(16, 185, 129, 0.12), 0 4px 12px rgba(0, 0, 0, 0.3)',
        'card': '0 8px 24px rgba(0, 0, 0, 0.25), 0 1px 2px rgba(255, 255, 255, 0.03)',
        'card-hover': '0 12px 32px rgba(0, 0, 0, 0.35), 0 1px 2px rgba(255, 255, 255, 0.05)',
      },
      borderRadius: {
        xl: '12px',
        '2xl': '16px',
        '3xl': '20px',
      },
      animation: {
        'pulse-slow': 'pulse 3s cubic-bezier(0.4, 0, 0.6, 1) infinite',
        'fade-in': 'fadeIn 0.3s ease-out forwards',
        'slide-up': 'slideUp 0.4s ease-out forwards',
      },
      keyframes: {
        fadeIn: {
          '0%': { opacity: '0' },
          '100%': { opacity: '1' },
        },
        slideUp: {
          '0%': { opacity: '0', transform: 'translateY(12px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
      },
    },
  },
  plugins: [],
};