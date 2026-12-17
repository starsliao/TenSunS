import { createApp } from 'vue'
import { createPinia } from 'pinia'

import 'normalize.css/normalize.css' // A modern alternative to CSS resets

import ElementPlus from 'element-plus'
import 'element-plus/dist/index.css'
import zhCn from 'element-plus/es/locale/lang/zh-cn'

import '@/styles/index.scss' // 全局样式

import App from './App'
import router from './router'
import { $store } from './store'

import installIcons from '@/icons' // svg + Element Plus 图标
import 'highlight.js/styles/xt256.css' // 代码高亮主题（highlight.js 本体由指令按需加载）
import './permission' // 路由权限控制
import clipboard from '@/directive/clipboard'
import highlight from '@/directive/highlight'
import waves from '@/directive/waves'

const app = createApp(App)

app.use(createPinia())
app.use(router)
app.use(ElementPlus, { locale: zhCn })
app.use(installIcons)
app.use(clipboard)
app.use(highlight)
app.use(waves)

// 兼容 Vuex 风格的 this.$store（迁移到 pinia 后保留，逐步改为直接使用 useXxxStore）
Object.defineProperty(app.config.globalProperties, '$store', {
  get: () => $store()
})

app.config.globalProperties.VER = 'v1.3.0'

app.config.errorHandler = (err, instance, info) => {
  // 统一收集未捕获的组件错误，避免单个页面出错导致整个应用白屏
  console.error(`【TenSunS】组件错误 (${info}):`, err)
}

app.mount('#app')
