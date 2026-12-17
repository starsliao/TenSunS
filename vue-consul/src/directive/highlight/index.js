import hljs from 'highlight.js'
import 'highlight.js/styles/xt256.css'

/**
 * 代码高亮指令（替代只支持 Vue 2 的 vue-highlightjs，用法保持一致）：
 *   <pre v-highlightjs="code"><code class="yaml yamlcode" /></pre>
 * 指令值为代码字符串，<code> 上的 class 指定语言（highlight.js 会自动识别）。
 */
function render(el, code) {
  const target = el.querySelector('code') || el
  target.textContent = code == null ? '' : String(code)
  // highlight.js 会跳过已处理过的元素，内容变化后需要先清掉标记
  target.removeAttribute('data-highlighted')
  try {
    hljs.highlightElement(target)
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
