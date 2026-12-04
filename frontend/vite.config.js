import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react-swc';

// In development the dashboard runs on :5173 and proxies API calls to the FastAPI server,
// so the browser always talks to its own origin (same as production).
const backend = process.env.KR_BACKEND_URL || 'http://127.0.0.1:8000';

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': backend,
      '/health': backend,
      '/ready': backend,
    },
  },
  build: {
    sourcemap: false,
    chunkSizeWarningLimit: 800,
  },
  test: {
    environment: 'jsdom',
  },
});
