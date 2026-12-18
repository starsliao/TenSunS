<template>
  <SelfResourceManager :config="config" />
</template>

<script setup>
// 自建 Kafka 管理。页面逻辑在公共组件 SelfResourceManager 里，这里只描述本资源的差异。
import SelfResourceManager from '@/components/SelfResourceManager'
import * as api from '@/api/selfkafka'

// config 是静态配置。放在 <script setup> 的顶层而不是 data() 里：
// 它不需要是响应式的，而且其中含有 api 模块对象，放进 data() 会让 Vue 递归地把它变成响应式。
const config = {
  api,
  uploadAction: '/api/selfkafka/upload',
  exportFile: 'selfkafka-list',
  exportHeader: [
    { label: '机房/公司', key: 'vendor' },
    { label: '租户/部门', key: 'account' },
    { label: '区域/项目', key: 'region' },
    { label: '分组/环境', key: 'group' },
    { label: '名称', key: 'name' },
    { label: '实例(IP:端口)', key: 'instance' },
    { label: '版本', key: 'ver' },
    { label: 'Exporter(IP:端口)', key: 'exporter' }
  ],
  // Kafka / ES 填的是「版本」和「Exporter 地址」，没有「系统」下拉
  verField: { label: '版本', placeholder: '例如：2.4.1' },
  exporterField: { label: 'Exporter', placeholder: '例如：10.0.0.26:9308' },
  defaultPort: '9092'
}
</script>
