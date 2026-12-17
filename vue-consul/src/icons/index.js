import SvgIcon from '@/components/SvgIcon' // svg 组件
import * as ElementPlusIconsVue from '@element-plus/icons-vue'
// 把 src/icons/svg 下的 svg 合并成雪碧图并插入页面（由 build/svg-sprite.js 插件提供）。
// <svg-icon> 组件通过 <use href="#icon-名称"> 引用这些图形，不引入这一行图标就不会显示。
import 'virtual:svg-icons-register'

// 全局注册 svg 雪碧图组件
export default function installIcons(app) {
  app.component('svg-icon', SvgIcon)
  // 全局注册 Element Plus 全部图标，模板里可直接写 <el-icon><Refresh /></el-icon>
  for (const [key, component] of Object.entries(ElementPlusIconsVue)) {
    app.component(key, component)
  }
}
