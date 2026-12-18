<template>
  <SelfResourceManager :config="config" />
</template>

<script setup>
// 自建Redis管理。页面逻辑在公共组件 SelfResourceManager 里，这里只描述本资源的差异。
import SelfResourceManager from '@/components/SelfResourceManager'
import * as api from '@/api/selfredis'

// config 是静态配置。放在 <script setup> 的顶层而不是 data() 里：
// 它不需要是响应式的，而且其中含有 api 模块对象，放进 data() 会让 Vue 递归地把它变成响应式。
const config = {
  api,
  uploadAction: '/api/selfredis/upload',
  exportFile: 'selfredis-list',
  exportHeader: [
    { label: '机房/公司', key: 'vendor' },
    { label: '租户/部门', key: 'account' },
    { label: '区域/项目', key: 'region' },
    { label: '分组/环境', key: 'group' },
    { label: '名称', key: 'name' },
    { label: '实例(IP:端口)', key: 'instance' },
    { label: '主机系统(linux/windows)', key: 'os' }
  ],
  // 「系统」字段：切换系统时端口跟着变
  osField: { label: '主机系统', formLabel: '主机' },
  osport: { linux: '6379', windows: '6379' }
}
</script>
