import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The screen calls /runs; Vite passes it on to the FastAPI server.
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/runs": {
        target: "http://127.0.0.1:8000",
        // If the server dies mid-stream, Vite keeps the browser's line open. Close it,
        // so the screen notices and reconnects.
        configure: (proxy) =>
          proxy.on("proxyRes", (fromServer, _request, toBrowser) =>
            fromServer.on("close", () => {
              if (!fromServer.complete) toBrowser.destroy();
            })),
      },
    },
  },
});
