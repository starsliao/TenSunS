/**
 * Vitest 的全局测试环境准备（在 vite.config.js 的 test.setupFiles 中引入）。
 */

// jsdom 没有 ResizeObserver，而 Element Plus 的表格、下拉等组件依赖它；
// 回调必须异步触发（同步触发时表格不会渲染行，显示「No data」）。
class ResizeObserverStub {
  constructor(callback) {
    this.callback = callback
    this.observed = new Set()
  }
  observe(target) {
    this.observed.add(target)
    setTimeout(() => {
      if (!this.observed.has(target)) return
      this.callback(
        [{ target, contentRect: { width: 800, height: 600, top: 0, left: 0, bottom: 600, right: 800, x: 0, y: 0 } }],
        this
      )
    }, 0)
  }
  unobserve(target) {
    this.observed.delete(target)
  }
  disconnect() {
    this.observed.clear()
  }
}

// 同时挂到 window 和 globalThis：组件在 jsdom 的 window 上查找，
// 而在 vitest 的 jsdom 环境里 globalThis（Node 的全局对象）与 window 可能不是同一个对象
if (typeof globalThis.ResizeObserver === 'undefined') {
  globalThis.ResizeObserver = ResizeObserverStub
}
if (typeof window !== 'undefined' && typeof window.ResizeObserver === 'undefined') {
  window.ResizeObserver = ResizeObserverStub
}

// jsdom 没有布局尺寸，Element Plus 的一些定位计算会读取这些属性
Object.defineProperties(HTMLElement.prototype, {
  offsetWidth: { configurable: true, get() { return 800 } },
  offsetHeight: { configurable: true, get() { return 600 } },
  clientWidth: { configurable: true, get() { return 800 } },
  clientHeight: { configurable: true, get() { return 600 } }
})

// jsdom 未实现 scrollIntoView / matchMedia 等，Element Plus 部分组件会调用
if (!Element.prototype.scrollIntoView) {
  Element.prototype.scrollIntoView = function() {}
}
if (typeof globalThis.matchMedia === 'undefined') {
  globalThis.matchMedia = () => ({ matches: false, media: '', addListener() {}, removeListener() {}, addEventListener() {}, removeEventListener() {}, dispatchEvent() { return false } })
}
if (!window.matchMedia) {
  window.matchMedia = () => ({
    matches: false,
    media: '',
    addListener() {},
    removeListener() {},
    addEventListener() {},
    removeEventListener() {},
    dispatchEvent() { return false }
  })
}
