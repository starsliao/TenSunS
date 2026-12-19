/**
 * SVG 雪碧图插件的测试。
 *
 * 这个插件出过两个问题，都是「构建通过、单元测试通过，但页面上明显不对」：
 * 1. 所有 symbol 的 viewBox 被写死成 0 0 1024 1024，而图标文件的实际画布是 128x100、128x64 等，
 *    图形被缩到画布一角，显示成一个模糊的小方块。
 * 2. 雪碧图 <svg> 被当成文档流里的普通 inline 元素插入 body，占了 300x150，
 *    把整个 #app 往下推了 154px。
 */
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

import svgSprite, { getViewBox } from '../../build/svg-sprite.js'

const HERE = path.dirname(fileURLToPath(import.meta.url))
const SVG_DIR = path.resolve(HERE, '../../src/icons/svg')
const VIRTUAL_ID = 'virtual:svg-icons-register'

function buildCode() {
  const plugin = svgSprite(SVG_DIR)
  return plugin.load(plugin.resolveId(VIRTUAL_ID))
}

/** 取出生成的 symbol 字符串 */
function symbols(code) {
  return JSON.parse(code.match(/var symbols = (".*?");\n/s)[1])
}

describe('getViewBox', () => {
  it('优先使用文件自带的 viewBox', () => {
    expect(getViewBox('<svg viewBox="0 0 1024 1024" width="128" height="128"><path/></svg>')).toBe(' viewBox="0 0 1024 1024"')
  })
  it('没有 viewBox 时由 width / height 推导', () => {
    expect(getViewBox('<svg width="128" height="100"><path/></svg>')).toBe(' viewBox="0 0 128 100"')
  })
  it('宽高带单位或都没有时不输出 viewBox', () => {
    expect(getViewBox('<svg><path/></svg>')).toBe('')
    expect(getViewBox('<svg width="1em" height="1em"><path/></svg>')).toBe('')
    expect(getViewBox('不是 svg')).toBe('')
  })
})

describe('雪碧图插件生成的 symbol', () => {
  const code = buildCode()
  const all = symbols(code)

  it('为每个 svg 文件生成一个 symbol，id 为 icon-文件名', () => {
    const files = [...code.matchAll(/icon-([a-z0-9-]+)"/g)].map(m => m[1])
    const expected = ['dashboard', 'example', 'eye-open', 'eye', 'form', 'link', 'nested', 'password', 'table', 'tree', 'user']
    for (const name of expected) {
      expect(all, `缺少 icon-${name}`).toContain(`<symbol id="icon-${name}"`)
    }
    expect((all.match(/<symbol /g) || []).length).toBeGreaterThanOrEqual(expected.length)
  })

  it('每个 symbol 的 viewBox 与其文件一致（不能是写死的值）', () => {
    const viewBoxes = Object.fromEntries(
      [...all.matchAll(/<symbol id="icon-([a-z0-9-]+)" viewBox="([^"]+)">/g)].map(m => [m[1], m[2]])
    )
    expect(viewBoxes.dashboard).toBe('0 0 128 100')
    expect(viewBoxes.eye).toBe('0 0 128 64')
    expect(viewBoxes.user).toBe('0 0 130 130')
    // 自带 viewBox 的文件保留原值
    expect(viewBoxes['eye-open']).toBe('0 0 1024 1024')
    // 各不相同的画布尺寸说明确实是逐个读取的
    expect(new Set(Object.values(viewBoxes)).size).toBeGreaterThan(1)
  })

  it('图形的坐标都落在自己的 viewBox 之内', () => {
    // 以 dashboard 为例：它的图形最大坐标约为 (128, 100)。viewBox 若被放大，图形就会缩到一角
    const body = all.match(/<symbol id="icon-dashboard"[^>]*>([\s\S]*?)<\/symbol>/)[1]
    const xs = [...body.matchAll(/[ML]\s*([\d.]+)\s+([\d.]+)/g)].map(m => +m[1])
    expect(Math.max(...xs)).toBeGreaterThan(100)
  })

  it('symbol 不带 fill 属性（它不是 symbol 的有效属性，颜色由使用方的 CSS 决定）', () => {
    expect(all).not.toMatch(/<symbol[^>]*\sfill=/)
  })

  it('去掉了文件里的 xml 声明、注释和最外层 <svg> 标签', () => {
    expect(all).not.toContain('<?xml')
    expect(all).not.toContain('<svg')
    expect(all).not.toContain('<!--')
  })
})

describe('雪碧图插入页面的方式', () => {
  const code = buildCode()

  it('<svg> 自身带 absolute + 0x0 + overflow hidden，不占文档流空间', () => {
    // 否则它会成为 body 里一个 300x150 的 inline 元素，把 #app 往下推 154px
    expect(code).toContain("svg.style.cssText = 'position:absolute;width:0;height:0;overflow:hidden'")
    // 样式必须设置在 <svg> 上，不能只设置在一个随后被丢弃的容器上
    expect(code).toContain('svg.id = ')
  })

  it('用 createElementNS 创建 svg 元素并挂在 body 的最前面，且重复执行不会重复插入', () => {
    expect(code).toContain("createElementNS('http://www.w3.org/2000/svg', 'svg')")
    expect(code).toContain('document.body.insertBefore(svg, document.body.firstChild)')
    expect(code).toContain("document.getElementById(")
    expect(code).toContain('aria-hidden')
  })

  it('实际执行一次：页面里出现不占空间的雪碧图，且重复执行不会重复插入', async () => {
    document.body.innerHTML = '<div id="app">应用</div>'
    // 把生成的模块代码当作普通函数体执行：export 语句换成 return
    const run = new Function('document', code.replace('export default symbols', 'return symbols'))
    const exported = run(document)
    expect(exported).toContain('<symbol id="icon-dashboard"')

    const sprite = document.querySelector('body > svg')
    expect(sprite).toBeTruthy()
    expect(sprite.getAttribute('aria-hidden')).toBe('true')
    expect(sprite.style.position).toBe('absolute')
    expect(sprite.style.width).toBe('0px')
    expect(sprite.style.overflow).toBe('hidden')
    expect(sprite.querySelectorAll('symbol').length).toBeGreaterThanOrEqual(11)
    // 雪碧图在 body 的最前面，#app 的内容没有被改动
    expect(document.body.firstElementChild).toBe(sprite)
    expect(document.querySelector('#app').textContent).toBe('应用')
    // 重复执行不会插入第二份
    run(document)
    expect(document.querySelectorAll('body > svg').length).toBe(1)
  })
})
