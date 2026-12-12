import { defineConfig } from "vitest/config"
import react from "@vitejs/plugin-react"
import tailwind from "@tailwindcss/vite"
import { fileURLToPath } from "node:url"

export default defineConfig({
  plugins: [react(), tailwind()],
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  server: { host: "127.0.0.1", port: 5173, strictPort: true,
    headers: { "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer" },
    fs: { allow: [fileURLToPath(new URL(".", import.meta.url))] },
    proxy: { "/api": {target: "http://127.0.0.1:8000", ws: true} } },
  test: { environment: "jsdom" },
})
