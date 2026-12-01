import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Fixed port so the backend / benchmarks can always reach the sandbox.
const server = { port: 5180, strictPort: true, host: true };

export default defineConfig({
  plugins: [react()],
  server,
  preview: server,
});
