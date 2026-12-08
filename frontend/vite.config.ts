import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// In development the SPA and the API share one origin through this proxy,
// exactly like in production behind nginx (session cookie + CSRF work the same).
// Port 8010, because 8000 is often taken by other local servers (e.g. Apache).
const backend = process.env.BACKEND_URL ?? "http://127.0.0.1:8010";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    strictPort: true,
    proxy: {
      "/api": { target: backend },
      "/admin": { target: backend },
      "/static": { target: backend },
    },
  },
  build: {
    outDir: "dist",
    sourcemap: false,
  },
});
