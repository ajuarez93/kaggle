import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// onnxruntime-web: the `extern-wasm` entry loads its runtime from `ort.env.wasm.wasmPaths`,
// which src/lib/embedder.js points at `?url` imports of the files in node_modules (served by
// Vite in dev, hashed assets in build; no second copy of the 15 MB binary).
export default defineConfig({
  plugins: [react()],
  resolve: { conditions: ['onnxruntime-web-use-extern-wasm'] },
  optimizeDeps: { exclude: ['onnxruntime-web'] },
  build: { target: 'es2022', chunkSizeWarningLimit: 1200 },
})
