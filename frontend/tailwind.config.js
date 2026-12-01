/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx,ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ['"Kantumruy Pro"', "Inter", "system-ui", "sans-serif"],
        khmer: ['"Kantumruy Pro"', "sans-serif"],
      },
      colors: {
        studio: {
          bg: "var(--bg-main)",
          panel: "var(--bg-panel)",
          elevated: "var(--bg-elevated)",
          border: "var(--border-color)",
          text: "var(--text-primary)",
          muted: "var(--text-secondary)",
          emerald: "#10B981",
          "emerald-hover": "#059669",
          blue: "#3B82F6",
          "blue-hover": "#2563EB",
        },
      },
    },
  },
  plugins: [],
};
