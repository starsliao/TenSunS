import { fileURLToPath, URL } from 'node:url'
import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'
import svgSprite from './build/svg-sprite.js'

// https://vite.dev/config/
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const devPort = Number(env.VITE_PORT) || 9528
  // 开发调试时的后端地址（非 nginx 模式），可用环境变量 VITE_API_TARGET 覆盖
  const apiTarget = env.VITE_API_TARGET || 'http://127.0.0.1:2026'

  return {
    base: '/',
    // index.html 在项目根（Vite 约定）；public/ 下的静态资源原样拷贝到 dist
    publicDir: 'public',
    plugins: [vue(), svgSprite(fileURLToPath(new URL('./src/icons/svg', import.meta.url)))],
    resolve: {
      alias: {
        '@': fileURLToPath(new URL('./src', import.meta.url))
      },
      // 项目里的导入习惯是不写扩展名（如 import App from './App'），
      // Vite 默认不会为 .vue 补扩展名，这里补上以免逐个修改导入语句
      extensions: ['.mjs', '.js', '.mts', '.ts', '.jsx', '.tsx', '.json', '.vue']
    },
    css: {
      preprocessorOptions: {
        scss: {
          api: 'modern-compiler'
        }
      }
    },
    server: {
      port: devPort,
      host: true,
      // 开发时把 /api 代理到后端，页面里 request-ops.js 的 baseURL 是 ''（相对路径）
      proxy: {
        '/api': {
          target: apiTarget,
          changeOrigin: true
        }
      }
    },
    build: {
      outDir: 'dist',
      assetsDir: 'static',
      sourcemap: false,
      chunkSizeWarningLimit: 1500,
      rolldownOptions: {
        output: {
          // Vite 8 基于 Rolldown：用 codeSplitting.groups 代替已废弃的 manualChunks 对象写法
          codeSplitting: {
            groups: [
              {
                name: 'element-plus',
                test: /[\\/]node_modules[\\/](element-plus|@element-plus)[\\/]/,
                priority: 30
              },
              {
                name: 'vue-vendor',
                test: /[\\/]node_modules[\\/](vue|vue-router|pinia|@vue)[\\/]/,
                priority: 20
              },
              {
                name: 'vendor',
                test: /[\\/]node_modules[\\/]/,
                priority: 10
              }
            ]
          }
        }
      }
    },
    test: {
      environment: 'jsdom',
      globals: true,
      setupFiles: ['./tests/setup.js'],
      include: ['tests/unit/**/*.spec.js']
    }
  }
})
