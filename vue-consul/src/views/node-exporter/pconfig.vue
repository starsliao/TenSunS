<template>
  <div class="app-container">
    <el-select v-model="services" multiple placeholder="请选择需要生成配置的服务" filterable collapse-tags clearable style="width: 300px" class="filter-item">
      <el-option v-for="item in services_list" :key="item" :label="item" :value="item" />
    </el-select>&nbsp;&nbsp;
    <el-select v-model="ostype" multiple placeholder="请选择系统" filterable clearable style="width: 200px" class="filter-item">
      <el-option v-for="item in ostype_list" :key="item" :label="item" :value="item" />
    </el-select>&nbsp;&nbsp;
    <el-radio-group v-model="sd_type" class="filter-item" style="margin-left: 10px;">
      <el-radio-button value="consul">Consul SD</el-radio-button>
      <el-radio-button value="http">HTTP SD</el-radio-button>
    </el-radio-group>
    <el-input v-if="sd_type === 'http'" v-model="sd_host" placeholder="TenSunS IP端口" clearable style="width: 190px;"
      class="filter-item" />&nbsp;&nbsp;
    <el-button class="filter-item" type="primary" :icon="MagicStick" @click="fetchEcsConfig">
      生成配置
    </el-button>
    <el-button v-clipboard:copy="configs" v-clipboard:success="onCopy" v-clipboard:error="onError" class="filter-item" type="warning" :icon="DocumentCopy">
      复制配置
    </el-button>
    <pre v-highlightjs="configs" style="line-height:120%"><code class="yaml yamlcode" /></pre>
  </div>
</template>

<script>
import { MagicStick, DocumentCopy } from '@element-plus/icons-vue'
import { getServicesList, getConfig } from '@/api/node-exporter'
export default {
  data() {
    return {
      MagicStick,
      DocumentCopy,
      listLoading: false,
      services: [],
      ostype: [],
      services_list: [],
      ostype_list: ['linux', 'windows'],
      services_dict: {},
      // 服务发现方式：consul = Prometheus 通过 Consul 自动发现；http = 通过 TenSunS 的 HTTP SD 接口发现
      // 默认使用 HTTP SD（无需 Prometheus 直连 Consul），需要时可在页面上切回 Consul SD
      sd_type: 'http',
      sd_host: '',
      configs: '该功能用于生成Prometheus的JOB配置：\n\n1. Consul SD：Prometheus通过Consul自动发现主机。\n2. HTTP SD：Prometheus通过TenSunS的HTTP SD接口自动发现主机，无需直连Consul。\n\n选择服务与系统类型后，点击生成配置。'
    }
  },
  created() {
    this.fetchEcsList()
  },
  methods: {
    onCopy() {
      this.$message({
        message: '复制成功！',
        type: 'success'
      })
    },
    onError() {
      this.$message.error('复制失败！')
    },
    fetchEcsList() {
      this.listLoading = true
      getServicesList().then(response => {
        this.services_list = response.services_list
        this.services_list.push('selfnode_exporter')
        this.listLoading = false
      })
    },
    fetchEcsConfig() {
      if (!this.services.length) {
        this.$message.warning('请先选择需要生成配置的服务')
        return
      }
      // 配置是按系统类型生成的（每个系统一个 job），不选会得到空配置
      if (!this.ostype.length) {
        this.$message.warning('请先选择系统类型（linux / windows）')
        return
      }
      this.listLoading = true
      this.services_dict.services_list = this.services
      this.services_dict.ostype_list = this.ostype
      this.services_dict.sd_type = this.sd_type
      this.services_dict.sd_host = this.sd_host
      getConfig(this.services_dict).then(response => {
        this.configs = response.configs
        this.listLoading = false
      })
    }
  }
}
</script>
<style>
  .yamlcode {
    font-family:'Consolas';
  }
  pre {
    max-height: 640px;
    white-space: pre-wrap;
    overflow:auto;
  }
</style>
