import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The screen calls /runs; Vite passes it on to the FastAPI server.
export default defineConfig({
  plugins: [react()],
  server: { proxy: { "/runs": "http://127.0.0.1:8000" } },
});
