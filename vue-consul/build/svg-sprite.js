import fs from 'node:fs'
import path from 'node:path'

const VIRTUAL_ID = 'virtual:svg-icons-register'
const RESOLVED_ID = '\0' + VIRTUAL_ID
const SPRITE_ID = '__svg__icons__dom__'

/**
 * SVG 雪碧图插件：把指定目录下的 svg 合并成 <symbol>，通过虚拟模块在页面插入 body。
 * 用法：import 'virtual:svg-icons-register'，页面中用 <use href="#icon-文件名" /> 引用。
 */
export default function svgSprite(dir) {
  let code = ''

  function build() {
    const symbols = fs.readdirSync(dir)
      .filter(file => file.endsWith('.svg'))
      .map(file => {
        const name = path.basename(file, '.svg')
        const inner = fs.readFileSync(path.join(dir, file), 'utf8')
          .replace(/<\?xml[^>]*>\s*/g, '')
          .replace(/<!DOCTYPE[^>]*>\s*/g, '')
          .replace(/<!--[^>]*-->/g, '')
          .replace(/<\/?svg[^>]*>/g, '')
        return `<symbol id="icon-${name}" viewBox="0 0 1024 1024" fill="currentColor">${inner}</symbol>`
      })
      .join('')
    code = `var symbols = ${JSON.stringify(symbols)};
if (typeof document !== 'undefined' && !document.getElementById('${SPRITE_ID}')) {
  var holder = document.createElement('div')
  holder.id = '${SPRITE_ID}'
  holder.style.cssText = 'position:absolute;width:0;height:0;overflow:hidden'
  holder.innerHTML = '<svg xmlns="http://www.w3.org/2000/svg" aria-hidden="true">' + symbols + '</svg>'
  document.body.insertBefore(holder.firstElementChild, document.body.firstChild)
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
