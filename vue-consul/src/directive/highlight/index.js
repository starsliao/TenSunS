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

async function render(el, code) {
  const target = el.querySelector('code') || el
  target.textContent = code == null ? '' : String(code)
  let hljs
  try {
    hljs = await loadHljs()
  } catch (e) {
    return // 加载失败时保留纯文本，不影响页面
  }
  // highlight.js 会跳过已处理过的元素，内容变化后需要先清掉标记
  target.removeAttribute('data-highlighted')
  try {
    hljs.default.highlightElement(target)
  } catch (e) {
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
