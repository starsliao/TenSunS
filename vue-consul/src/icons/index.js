import SvgIcon from '@/components/SvgIcon' // svg 组件
import * as ElementPlusIconsVue from '@element-plus/icons-vue'

// 全局注册 svg 雪碧图组件
export default function installIcons(app) {
  app.component('svg-icon', SvgIcon)
  // 全局注册 Element Plus 全部图标，模板里可直接写 <el-icon><Refresh /></el-icon>
  for (const [key, component] of Object.entries(ElementPlusIconsVue)) {
    app.component(key, component)
  }
}
