
import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath } from "node:url";

export default defineConfig(({ mode }) => {

  const rootDirectory = fileURLToPath(
    new URL("../", import.meta.url)
  );

  const env = loadEnv(
    mode,
    rootDirectory,
    "BUDGET_API_KEY"
  );

  return {
    plugins: [react()],

    server: {
      host: "127.0.0.1",
      port: 5173,
      strictPort: true,

      proxy: {
        "/api": {
          target: "http://127.0.0.1:8000",

          changeOrigin: true,

          rewrite: (path) =>
            path.replace(/^\/api/, ""),

          headers: {
            "x-api-key": env.BUDGET_API_KEY,
          },
        },
      },
    },
  };
});
