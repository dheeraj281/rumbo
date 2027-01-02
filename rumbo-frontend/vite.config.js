import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig(({ mode }) => {
  const target = loadEnv(mode, process.cwd(), '').RUMBO_API || 'http://127.0.0.1:8000';
  // The browser only ever talks to one address, so the login cookie works and CORS never gets involved.
  const proxy = { '/api': { target }, '/auth': { target } };
  return {
    plugins: [react()],
    server: { port: 5173, strictPort: true, proxy },
    preview: { port: 5173, strictPort: true, proxy },
  };
});
