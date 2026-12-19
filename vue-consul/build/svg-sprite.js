import fs from 'node:fs'
import path from 'node:path'

const VIRTUAL_ID = 'virtual:svg-icons-register'
const RESOLVED_ID = '\0' + VIRTUAL_ID
const SPRITE_ID = '__svg__icons__dom__'

/**
 * 取出 svg 根元素上的 viewBox；文件没有写 viewBox 时，由 width / height 推导。
 *
 * 每个图标的画布大小各不相同（如 128x100、128x64、128x128），必须逐个保留：
 * 统一写成固定值会把图形缩到画布的一角，图标显示成一个模糊的小方块。
 * 两者都没有时返回空字符串（symbol 不带 viewBox，按原始坐标显示）。
 */
function getViewBox(source) {
  const root = source.match(/<svg\b[^>]*>/)
  if (!root) return ''
  const tag = root[0]
  const viewBox = tag.match(/\bviewBox\s*=\s*["']([^"']+)["']/)
  if (viewBox) return ` viewBox="${viewBox[1]}"`
  const width = tag.match(/\bwidth\s*=\s*["']([\d.]+)["']/)
  const height = tag.match(/\bheight\s*=\s*["']([\d.]+)["']/)
  if (width && height) return ` viewBox="0 0 ${width[1]} ${height[1]}"`
  return ''
}

/**
 * SVG 雪碧图插件：把指定目录下的 svg 合并成 <symbol>，通过虚拟模块在页面插入 body。
 * 用法：import 'virtual:svg-icons-register'，页面中用 <use href="#icon-文件名" /> 引用。
 *
 * symbol 不带 fill 属性：它不是 symbol 的有效属性，颜色由使用方的 CSS
 * （.svg-icon { fill: currentColor }）决定，与迁移前一致。
 */
export default function svgSprite(dir) {
  let code = ''

  function build() {
    const symbols = fs.readdirSync(dir)
      .filter(file => file.endsWith('.svg'))
      .map(file => {
        const name = path.basename(file, '.svg')
        const source = fs.readFileSync(path.join(dir, file), 'utf8')
        const viewBox = getViewBox(source)
        const inner = source
          .replace(/<\?xml[^>]*>\s*/g, '')
          .replace(/<!DOCTYPE[^>]*>\s*/g, '')
          .replace(/<!--[^>]*-->/g, '')
          .replace(/<\/?svg[^>]*>/g, '')
        return `<symbol id="icon-${name}"${viewBox}>${inner}</symbol>`
      })
      .join('')
    // 雪碧图 <svg> 本身必须脱离文档流且不占空间（absolute + 0x0 + overflow hidden）。
    // 这些样式要直接写在 <svg> 上：把它放进一个带样式的 <div> 再只把 <svg> 取出来插入 body，
    // <svg> 会变成文档流里一个 300x150 的 inline 元素，把整个 #app 往下推 154px。
    code = `var symbols = ${JSON.stringify(symbols)};
if (typeof document !== 'undefined' && !document.getElementById('${SPRITE_ID}')) {
  var svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg')
  svg.id = '${SPRITE_ID}'
  svg.setAttribute('aria-hidden', 'true')
  svg.style.cssText = 'position:absolute;width:0;height:0;overflow:hidden'
  svg.innerHTML = symbols
  document.body.insertBefore(svg, document.body.firstChild)
}
export default symbols`
  }

  build()

  return {
    name: 'tensuns-svg-sprite',
    enforce: 'pre',
    resolveId(id) {
      return id === VIRTUAL_ID ? RESOLVED_ID : undefined
    },
    load(id) {
      return id === RESOLVED_ID ? code : undefined
    },
    configureServer(server) {
      server.watcher.add(dir)
      for (const event of ['add', 'change', 'unlink']) {
        server.watcher.on(event, file => {
          if (path.dirname(file) === dir) build()
        })
      }
    }
  }
}

export { getViewBox }
