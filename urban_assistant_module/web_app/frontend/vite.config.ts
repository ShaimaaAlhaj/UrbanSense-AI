import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// https://vite.dev/config/
export default defineConfig({
  // Phase 12B TASK 6/7. Relative asset URLs so one build runs from any mount point:
  // the dev server at /, and - for authenticated Esri imagery - from /platform/ on
  // port 8715, which is the origin the ArcGIS key's referrer allowlist contains.
  base: './',
  plugins: [
    react(),
    tailwindcss(),
    {
      name: 'serve-nested-html',
      configureServer(server) {
        server.middlewares.use((req, _res, next) => {
          if (req.url === '/traffic' || req.url === '/traffic/') {
            req.url = '/traffic/index.html';
          } else if (req.url === '/heat' || req.url === '/heat/') {
            req.url = '/heat/index.html';
          }
          next();
        });
      }
    }
  ],
  server: {
    port: 5174,
    host: true,
    headers: {
      'X-Content-Type-Options': 'nosniff',
      'Referrer-Policy': 'strict-origin-when-cross-origin'
    },
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      // Phase 12B TASK 6. The Urban Assistant runs as its own service on 8715
      // (that port is fixed: it is what the ArcGIS key's referrer allowlist
      // contains). Proxying it under /assistant keeps the embedded page
      // SAME-ORIGIN with the twin, so no CORS is needed in development and the
      // production build can point at a reverse proxy with no code change.
      // changeOrigin is deliberately false: the assistant's imagery proxy checks
      // the referrer, and rewriting the Host would break that check.
      '/assistant': {
        target: 'http://localhost:8715',
        changeOrigin: false,
        // No rewrite: the assistant serves /assistant/... itself (it strips the
        // prefix and rebases its HTML), so the paths the page emits stay valid.
      },
    },
  },
  preview: {
    port: 5174,
    headers: {
      'X-Content-Type-Options': 'nosniff',
      'Referrer-Policy': 'strict-origin-when-cross-origin'
    }
  },
  build: {
    cssMinify: true,
    target: 'esnext',
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (id.includes('node_modules/react') || id.includes('node_modules/react-dom')) {
            return 'vendor';
          }
          if (id.includes('node_modules/lucide-react')) {
            return 'icons';
          }
        }
      }
    }
  }
})
