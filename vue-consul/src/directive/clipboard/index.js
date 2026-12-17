/**
 * 剪贴板指令（替代只支持 Vue 2 的 vue-clipboard2，参数名保持一致）：
 *   <el-button v-clipboard:copy="text" v-clipboard:success="onCopy" v-clipboard:error="onError" />
 * :copy 的值是要复制的文本；:success / :error 是复制成功/失败的回调函数。
 *
 * 同一个元素上会同时出现带不同参数的三个 v-clipboard，它们是三个独立的指令实例，
 * 因此共用挂在元素上的一个状态对象（STATE）来协同。
 */

const STATE = '_clipboardState'

// 把文本写入剪贴板：优先用异步 Clipboard API，非安全上下文（http）或旧浏览器降级到 execCommand
export function copyText(text) {
  const value = text == null ? '' : String(text)
  if (typeof navigator !== 'undefined' && navigator.clipboard && window.isSecureContext) {
    return navigator.clipboard.writeText(value)
  }
  return new Promise((resolve, reject) => {
    const textarea = document.createElement('textarea')
    textarea.value = value
    textarea.style.cssText = 'position:fixed;top:-1000px;left:-1000px;opacity:0;'
    textarea.setAttribute('readonly', '')
    document.body.appendChild(textarea)
    textarea.select()
    let ok = false
    try {
      ok = document.execCommand('copy')
    } catch (e) {
      ok = false
    }
    document.body.removeChild(textarea)
    ok ? resolve(value) : reject(new Error('复制失败，请手动复制'))
  })
}

function getState(el) {
  if (!el[STATE]) {
    el[STATE] = { text: '', handlers: {}, onClick: null }
  }
  return el[STATE]
}

function bindClick(el) {
  const state = getState(el)
  if (state.onClick) return
  state.onClick = () => {
    copyText(state.text).then(
      text => state.handlers.success && state.handlers.success(text),
      error => state.handlers.error && state.handlers.error(error)
    )
  }
  el.addEventListener('click', state.onClick)
}

const clipboard = {
  mounted(el, binding) {
    const state = getState(el)
    if (binding.arg === 'copy') {
      state.text = binding.value
      bindClick(el)
    } else if (typeof binding.value === 'function') {
      state.handlers[binding.arg] = binding.value
    }
  },
  updated(el, binding) {
    const state = getState(el)
    if (binding.arg === 'copy') {
      state.text = binding.value
      bindClick(el)
    } else if (typeof binding.value === 'function') {
      state.handlers[binding.arg] = binding.value
    }
  },
  beforeUnmount(el) {
    const state = el[STATE]
    if (!state) return
    if (state.onClick) el.removeEventListener('click', state.onClick)
    delete el[STATE]
  }
}

export default {
  install(app) {
    app.directive('clipboard', clipboard)
  },
  copyText
}
