<template>
  <div v-if="!item.hidden">
    <template v-if="hasOneShowingChild(item.children,item) && (!onlyOneChild.children||onlyOneChild.noShowingChildren)&&!item.alwaysShow">
      <app-link v-if="onlyOneChild.meta" :to="resolvePath(onlyOneChild.path)">
        <el-menu-item :index="resolvePath(onlyOneChild.path)" :class="{'submenu-title-noDropdown':!isNest}">
          <item :icon="onlyOneChild.meta.icon||(item.meta&&item.meta.icon)" :title="onlyOneChild.meta.title" />
        </el-menu-item>
      </app-link>
    </template>

    <el-sub-menu v-else ref="subMenu" :index="resolvePath(item.path)" popper-append-to-body>
      <template #title>
        <item v-if="item.meta" :icon="item.meta && item.meta.icon" :title="item.meta.title" />
      </template>
      <sidebar-item
        v-for="child in item.children"
        :key="child.path"
        :is-nest="true"
        :item="child"
        :base-path="resolvePath(child.path)"
        class="nest-menu"
      />
    </el-sub-menu>
  </div>
</template>

<script>
import { isExternal } from '@/utils/validate'
import Item from './Item'
import AppLink from './Link'

// 拼接路由路径（替代 Node 的 path.resolve，浏览器环境下不可用）：
// 与 path.resolve(basePath, routePath) 在本项目的用法下结果一致——
// routePath 为绝对路径时直接返回，否则拼在 basePath 后面，并规范化多余的斜杠。
function joinPath(basePath, routePath) {
  if (routePath.startsWith('/')) return routePath
  if (!routePath) return basePath || '/'
  return `${basePath.replace(/\/+$/, '')}/${routePath.replace(/^\/+/, '')}`
}

export default {
  name: 'SidebarItem',
  components: { Item, AppLink },
  props: {
    // 路由对象
    item: {
      type: Object,
      required: true
    },
    isNest: {
      type: Boolean,
      default: false
    },
    basePath: {
      type: String,
      default: ''
    }
  },
  data() {
    // 用非响应式属性临时保存「唯一可显示的子路由」
    this.onlyOneChild = null
    return {}
  },
  methods: {
    hasOneShowingChild(children = [], parent) {
      const showingChildren = children.filter(item => {
        if (item.hidden) {
          return false
        } else {
          // 临时保存（只有一个可显示的子路由时会用到）
          this.onlyOneChild = item
          return true
        }
      })

      // 只有一个子路由时，默认直接显示该子路由
      if (showingChildren.length === 1) {
        return true
      }

      // 没有可显示的子路由时，显示父路由自身
      if (showingChildren.length === 0) {
        this.onlyOneChild = { ... parent, path: '', noShowingChildren: true }
        return true
      }

      return false
    },
    resolvePath(routePath) {
      if (isExternal(routePath)) {
        return routePath
      }
      if (isExternal(this.basePath)) {
        return this.basePath
      }
      return joinPath(this.basePath, routePath)
    }
  }
}
</script>
