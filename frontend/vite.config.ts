import path from 'node:path'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

const apiProxyTarget = process.env.VITE_API_URL || 'http://127.0.0.1:8000'
const proxyPaths = [
  '/health',
  '/info',
  '/predict',
  '/rent',
  '/scorecard',
  '/optimize',
  '/index',
  '/areas',
  '/locations',
  '/ml',
]

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      '@': path.resolve(import.meta.dirname, './src'),
    },
  },
  build: {
    rolldownOptions: {
      output: {
        codeSplitting: {
          groups: [
            {
              name: 'vendor-react',
              test: /[\\/]node_modules[\\/](react|react-dom|scheduler|@base-ui|lucide-react)[\\/]/,
            },
            {
              name: 'vendor-motion',
              test: /[\\/]node_modules[\\/](motion|framer-motion)[\\/]/,
            },
            {
              name: 'vendor-recharts',
              test: /[\\/]node_modules[\\/](recharts|d3-.*|victory-vendor)[\\/]/,
            },
            {
              name: 'vendor-leaflet',
              test: /[\\/]node_modules[\\/](leaflet|react-leaflet|@react-leaflet)[\\/]/,
            },
          ],
        },
      },
    },
  },
  server: {
    proxy: Object.fromEntries(
      proxyPaths.map((p) => [
        p,
        {
          target: apiProxyTarget,
          changeOrigin: true,
        },
      ]),
    ),
  },
})
