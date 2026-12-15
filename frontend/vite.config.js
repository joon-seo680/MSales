import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// 개발 모드: API 는 FastAPI(8100)로 전달. main(5173/8000)과 겹치지 않는 포트를 쓴다
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5174,
    proxy: { '/api': 'http://127.0.0.1:8100' },
  },
})
