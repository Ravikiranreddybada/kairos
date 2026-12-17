import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// The browser never holds an API key: the dev proxy adds it on the way to FastAPI.
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "KAIROS_");
  const target = env.KAIROS_API_URL ?? "http://localhost:8000";
  const apiKey = env.KAIROS_WEB_API_KEY ?? "dev-read-key";
  const neonAuth = new URL(
    env.KAIROS_NEON_AUTH_URL ?? "https://ep-winter-haze-ber53nvu.neonauth.c-9.us-east-2.aws.neon.tech/neondb/auth",
  );
  return {
    plugins: [react(), tailwindcss()],
    server: {
      port: 5188,
      proxy: {
        "/neon-auth": {
          target: neonAuth.origin,
          changeOrigin: true,
          rewrite: (path) => path.replace(/^\/neon-auth/, neonAuth.pathname),
        },
        "/v1": {
          target,
          changeOrigin: true,
          headers: { "X-API-Key": apiKey },
        },
      },
    },
  };
});
