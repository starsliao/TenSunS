<template>
  <div class="app-container">
    <el-radio-group v-model="sd_type" class="filter-item">
      <el-radio-button value="consul">Consul SD</el-radio-button>
      <el-radio-button value="http">HTTP SD</el-radio-button>
    </el-radio-group>
    <el-input v-if="sd_type === 'http'" v-model="sd_host" placeholder="TenSunS IP端口" clearable style="width: 190px;"
      class="filter-item" />&nbsp;&nbsp;
    <el-button class="filter-item" type="primary" :icon="MagicStick" @click="fetchPconfig">
      生成配置
    </el-button>
    <el-button v-clipboard:copy="pconfig" v-clipboard:success="onCopy" v-clipboard:error="onError" class="filter-item" type="warning" :icon="DocumentCopy">
      复制配置
    </el-button>
    <pre v-highlightjs="pconfig" style="line-height:120%"><code class="yaml yamlcode" /></pre>
  </div>
</template>

<script>
import { MagicStick, DocumentCopy } from '@element-plus/icons-vue'
import { getPconfig } from '@/api/blackbox'
export default {
  data() {
    return {
      MagicStick,
      DocumentCopy,
      listLoading: false,
      sd_type: 'http',
      sd_host: '',
      pconfig: ''
    }
  },
  created() {
    this.fetchPconfig()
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
    fetchPconfig() {
      this.listLoading = true
      getPconfig({ sd_type: this.sd_type, sd_host: this.sd_host }).then(response => {
        this.pconfig = response.pconfig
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
