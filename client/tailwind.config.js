/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        police: {
          50: '#f4f6fa',
          100: '#e8ecf5',
          200: '#ccd5ea',
          300: '#9faeda',
          400: '#6c81c5',
          500: '#475bb0',
          600: '#374696',
          700: '#2e377a',
          800: '#292f64',
          900: '#242854',
          950: '#0b0c16',
        },
        slate: {
          950: '#030712',
          900: '#0f172a',
          800: '#1e293b',
          750: '#1b2330', // custom dark surface
        }
      },
      fontFamily: {
        sans: ['Outfit', 'Inter', 'sans-serif'],
      },
    },
  },
  plugins: [],
}
