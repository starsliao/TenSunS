/**
 * 代码高亮指令（替代只支持 Vue 2 的 vue-highlightjs，用法保持一致）：
 *   <pre v-highlightjs="code"><code class="yaml yamlcode" /></pre>
 * 指令值为代码字符串，<code> 上的 class 指定语言（highlight.js 会自动识别）。
 *
 * highlight.js 体积较大（约 300KB gzip），且只有少数页面用到，
 * 所以这里不在入口静态引入，而是在指令第一次使用时才动态加载。
 */
let hljsPromise = null

function loadHljs() {
  if (!hljsPromise) {
    hljsPromise = import('highlight.js')
  }
  return hljsPromise
}

// 每个元素的高亮序号：内容变化时 +1。await 之后只有最新的一次调用才继续执行。
const tokens = new WeakMap()

function setText(el, code) {
  const target = el.querySelector('code') || el
  // 用 textContent 写入：内容里的 < > & 会被当作文本，不会被当成标签解析。
  // 这一步同时清掉上一次高亮生成的 <span>。
  target.textContent = code == null ? '' : String(code)
  return target
}

async function render(el, code) {
  const token = (tokens.get(el) || 0) + 1
  tokens.set(el, token)
  // 先显示纯文本：highlight.js 是按需加载的，不等它加载完就有内容可看
  setText(el, code)
  let hljs
  try {
    hljs = await loadHljs()
  } catch {
    return // 加载失败时保留纯文本，不影响页面
  }
  // 期间内容又变过：这一次已经过期，交给后一次调用处理。
  // 不做这个判断的话，两次调用会相继对同一个元素高亮：第二次面对的是第一次生成的 <span>，
  // highlight.js 会报「代码块里有未转义的 HTML」。
  if (token !== tokens.get(el)) return

  const target = setText(el, code)
  // highlight.js 会跳过已处理过的元素
  target.removeAttribute('data-highlighted')
  try {
    hljs.default.highlightElement(target)
  } catch {
    // 语言未知等异常不应影响页面，保留纯文本即可
  }
}

export default {
  install(app) {
    app.directive('highlightjs', {
      mounted(el, binding) {
        render(el, binding.value)
      },
      updated(el, binding) {
        if (binding.value !== binding.oldValue) render(el, binding.value)
      }
    })
  }
}
