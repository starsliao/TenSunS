import fs from 'node:fs'
import path from 'node:path'
import zlib from 'node:zlib'

// 只预压缩文本类资源；图片等本身已压缩的格式没有收益
const INCLUDE = /\.(js|mjs|css|html|svg|json|map|txt)$/
// 太小的文件压缩后反而可能更大，且节省有限
const THRESHOLD = 1024

/**
 * 预压缩插件：为构建产物额外生成 .gz 文件。
 * nginx 配置里的 `gzip_static on` 会直接发送这些预压缩文件，
 * 无需在每次请求时现场压缩（原先由 webpack 的 compression-webpack-plugin 生成）。
 */
export default function precompress() {
  return {
    name: 'tensuns-precompress',
    apply: 'build',
    enforce: 'post',
    closeBundle() {
      // 以配置的输出目录为准（vite.config.js 显式指定了 root，不能用 cwd）
      const outDir = path.resolve(this.environment?.config?.build?.outDir || 'dist')
      if (!fs.existsSync(outDir)) return
      let count = 0
      const walk = dir => {
        for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
          const full = path.join(dir, entry.name)
          if (entry.isDirectory()) {
            walk(full)
            continue
          }
          if (!INCLUDE.test(entry.name)) continue
          const data = fs.readFileSync(full)
          if (data.length < THRESHOLD) continue
          const gz = zlib.gzipSync(data, { level: 9 })
          // 仅在确实变小时输出
          if (gz.length < data.length) {
            fs.writeFileSync(`${full}.gz`, gz)
            count += 1
          }
        }
      }
      walk(outDir)
      // 输出到 stderr，避免干扰 Vite 自身的产物列表
      console.error(`预压缩：已生成 ${count} 个 .gz 文件`)
    }
  }
}
