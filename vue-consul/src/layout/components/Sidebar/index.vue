<template>
  <div :class="{'has-logo':showLogo}">
    <logo v-if="showLogo" :collapse="isCollapse" />
    <el-scrollbar wrap-class="scrollbar-wrapper">
      <el-menu
        :default-active="activeMenu"
        :collapse="isCollapse"
        :unique-opened="false"
        :collapse-transition="false"
        mode="vertical"
        class="sidebar-menu"
      >
        <sidebar-item v-for="route in routes" :key="route.path" :item="route" :base-path="route.path" />
      </el-menu>
    </el-scrollbar>
  </div>
</template>

<script>
import Logo from './Logo'
import SidebarItem from './SidebarItem'
import { constantRoutes } from '@/router'

export default {
  components: { SidebarItem, Logo },
  computed: {
    routes() {
      // 侧边栏需要带 children 的原始路由树，直接使用导出的路由表
      return constantRoutes
    },
    activeMenu() {
      const route = this.$route
      const { meta, path } = route
      // 如果设置了 meta.activeMenu，侧边栏高亮指定的路径
      if (meta.activeMenu) {
        return meta.activeMenu
      }
      return path
    },
    showLogo() {
      return this.$store.state.settings.sidebarLogo
    },
    isCollapse() {
      return !this.$store.state.app.sidebar.opened
    }
  }
}
</script>

<style lang="scss" scoped>
// 菜单配色通过 Element Plus 的 CSS 变量设置（background-color / text-color 等属性已被官方标记为废弃）
// 具体颜色值在 src/styles/sidebar.scss 中通过 .sidebar-menu 类定义
.sidebar-menu {
  border-right: none;
}
</style>
