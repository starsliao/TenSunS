<template>
  <el-icon v-if="isElement" class="sub-el-icon">
    <component :is="iconComponent" />
  </el-icon>
  <svg-icon v-else-if="icon" :icon-class="icon" class="sub-el-icon" />
  <span v-if="title">{{ title }}</span>
</template>

<script>
import { resolveElementIcon } from '@/icons/element-icon-map'

// 菜单项：图标可以是 svg 雪碧图名（如 dashboard），也可以是 Element UI 的图标类名（el-icon-xxx）
export default {
  name: 'MenuItem',
  props: {
    icon: {
      type: String,
      default: ''
    },
    title: {
      type: String,
      default: ''
    }
  },
  computed: {
    isElement() {
      return /^el-icon-/.test(this.icon || '')
    },
    iconComponent() {
      return this.isElement ? resolveElementIcon(this.icon) : null
    }
  }
}
</script>

<style scoped>
.sub-el-icon {
  color: currentColor;
  width: 1em;
  height: 1em;
  vertical-align: -0.15em;
}
</style>
