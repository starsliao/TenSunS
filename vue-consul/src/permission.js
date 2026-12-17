import router from './router'
import { $store } from './store'
import { ElMessage } from 'element-plus'
import NProgress from 'nprogress' // 进度条
import 'nprogress/nprogress.css' // 进度条样式
import { getToken } from '@/utils/auth' // 从 cookie 取 token
import getPageTitle from '@/utils/get-page-title'

NProgress.configure({ showSpinner: false }) // NProgress 配置

const whiteList = ['/login'] // 免登录白名单

// 路由守卫：Vue Router 新版通过返回值进行跳转/取消，不再使用 next()
router.beforeEach(async(to) => {
  // 启动进度条
  NProgress.start()

  // 设置页面标题
  document.title = getPageTitle(to.meta.title)

  // 判断用户是否已登录
  const hasToken = getToken()

  if (hasToken) {
    if (to.path === '/login') {
      // 已登录则跳转到首页
      return { path: '/' }
    }
    if ($store().getters.name) {
      return true
    }
    try {
      // 获取用户信息
      await $store().dispatch('user/getInfo')
      return true
    } catch (error) {
      // 移除 token 并回到登录页重新登录
      await $store().dispatch('user/resetToken')
      ElMessage.error(error || 'Has Error')
      return `/login?redirect=${to.path}`
    }
  }

  /* 未登录 */
  if (whiteList.indexOf(to.path) !== -1) {
    // 在免登录白名单里，直接进入
    return true
  }
  // 其它没有权限访问的页面重定向到登录页
  return `/login?redirect=${to.path}`
})

router.afterEach(() => {
  // 结束进度条
  NProgress.done()
})
