export default {
  // 背景：vue-admin-template 用这个 mixin 修补 Element UI 在 iOS 设备上的一个问题——
  // 点击侧边栏子菜单后会误触发 mouseleave，导致菜单刚展开又被收起
  // （https://github.com/PanJiaChen/vue-element-admin/issues/1135）。
  // 它通过改写组件内部方法 this.$refs.subMenu.handleMouseleave 实现。
  //
  // 迁移到 Element Plus 后：组件已完全重写，不再暴露 handleMouseleave 这个内部方法，
  // 该问题在 Element Plus 中已不存在。因此这里保留 mixin 文件与引用（避免别处 import 报错），
  // 但不再做任何内部修补，以免依赖组件的私有实现。
}
