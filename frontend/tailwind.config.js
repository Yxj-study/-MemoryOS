/** @type {import('tailwindcss').Config} */
export default {
  darkMode: ["class"],
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: [
          "Inter",
          "Noto Sans SC",
          "Source Han Sans SC",
          "PingFang SC",
          "Microsoft YaHei",
          "system-ui",
          "sans-serif",
        ],
        serif: [
          "Noto Serif SC",
          "Source Han Serif SC",
          "Songti SC",
          "Georgia",
          "serif",
        ],
      },
      colors: {
        canvas: "var(--canvas)",
        surface: "var(--surface)",
        card: "var(--card)",
        border: "var(--border)",
        ink: {
          DEFAULT: "var(--ink)",
          muted: "var(--ink-muted)",
          subtle: "var(--ink-subtle)",
        },
        accent: {
          DEFAULT: "var(--accent)",
          soft: "var(--accent-soft)",
          fg: "var(--accent-fg)",
        },
        warm: {
          DEFAULT: "var(--warm)",
          soft: "var(--warm-soft)",
        },
        autumn: {
          DEFAULT: "var(--autumn)",
          soft: "var(--autumn-soft)",
        },
        danger: {
          DEFAULT: "var(--danger)",
          soft: "var(--danger-soft)",
        },
      },
      borderRadius: {
        xl: "0.9rem",
        "2xl": "1.15rem",
      },
      boxShadow: {
        soft: "0 1px 2px rgba(24, 30, 26, 0.04), 0 8px 24px -12px rgba(24, 30, 26, 0.08)",
        card: "0 1px 2px rgba(24, 30, 26, 0.05)",
      },
    },
  },
  plugins: [],
};
