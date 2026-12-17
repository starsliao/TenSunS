import waves from './waves'

// 波纹指令：v-waves，与原 vue-admin-template 的行为一致（生命周期钩子改为 Vue 3 的名称）
export default {
  install(app) {
    app.directive('waves', waves)
  },
  ...waves
}
