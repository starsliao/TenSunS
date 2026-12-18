import path from 'node:path'
import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'
import svgSprite from './build/svg-sprite.js'
import precompress from './build/precompress.js'

// https://vite.dev/config/
export default defineConfig(({ mode }) => {
  // 根目录统一取 process.cwd()，别名也基于它。
  // 所有路径必须保持同一种写法：在 Windows + Git Bash 下，cwd 的盘符大小写（e:\）
  // 可能与文件系统真实路径（E:\）不同，如果混用两种写法，
  // Vitest 会把 src/ 下的模块当成另一个项目，导致依赖（如 pinia）被加载成两份。
  const root = process.cwd()
  const env = loadEnv(mode, root, '')
  const devPort = Number(env.VITE_PORT) || 9528
  // 开发调试时的后端地址（非 nginx 模式），可用环境变量 VITE_API_TARGET 覆盖
  const apiTarget = env.VITE_API_TARGET || 'http://127.0.0.1:2026'

  return {
    root,
    base: '/',
    // index.html 在项目根（Vite 约定）；public/ 下的静态资源原样拷贝到 dist
    publicDir: 'public',
    plugins: [vue(), svgSprite(path.join(root, 'src/icons/svg')), precompress()],
    resolve: {
      alias: {
        '@': path.join(root, 'src')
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
          // priority 越大越先匹配；下面两个大体积的库只在个别页面/操作时才用到，单独成块、按需加载，
          // 避免被并进首屏就要加载的 vendor
          codeSplitting: {
            groups: [
              {
                // 导出 Excel 用的 write-excel-file 及其唯一的前端依赖 fflate（压缩）：
                // 只在点「导出」时才加载。archiver-node 只用于 Node 端，不会进浏览器包
                name: 'excel-export',
                test: /[\\/]node_modules[\\/](write-excel-file|fflate)[\\/]/,
                priority: 40
              },
              {
                // highlight.js：Prometheus 配置等页面的代码高亮（由指令按需加载）。
                // 只匹配 JS 入口；样式文件（styles/*.css）不归入此块，否则入口静态引入样式时
                // 会把整个高亮库一起拉进首屏
                name: 'highlight',
                test: /[\\/]node_modules[\\/]highlight\.js[\\/](lib|es|c\.js|index)/,
                priority: 40
              },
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
