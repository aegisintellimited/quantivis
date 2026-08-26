/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        // Carried forward from the existing Aegis Exposure Engine /
        // BaitCheck brand system, not a fresh palette — this platform is a
        // continuation of that product, not a new one.
        navy: {
          DEFAULT: "#0F1E3D",
          light: "#1F3864",
        },
        accent: {
          DEFAULT: "#2E75B6",
        },
        gold: {
          DEFAULT: "#B8972A",
        },
        surface: {
          DEFAULT: "#0B1730",
          raised: "#132247",
          card: "#16284F",
        },
      },
      fontFamily: {
        sans: ["Inter", "system-ui", "sans-serif"],
        mono: ["JetBrains Mono", "monospace"],
      },
      boxShadow: {
        card: "0 1px 2px rgba(0,0,0,0.3), 0 8px 24px -8px rgba(0,0,0,0.5)",
      },
    },
  },
  plugins: [],
};
