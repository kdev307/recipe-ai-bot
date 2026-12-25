import typography from "@tailwindcss/typography";

/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        leaf: { 50: "#eef4ec", 100: "#dbe7d7", 200: "#bdd2b7", 600: "#2f6b45", 700: "#245537", 900: "#16331f" },
        tomato: { 50: "#fdecea", 600: "#c93a26", 700: "#a62d1c" },
        yolk: { 200: "#ffe49a", 400: "#f7bf33" },
      },
      fontFamily: {
        sans: ['"Figtree Variable"', "system-ui", "sans-serif"],
        display: ['"Bricolage Grotesque Variable"', '"Figtree Variable"', "sans-serif"],
      },
    },
  },
  plugins: [typography],
};
