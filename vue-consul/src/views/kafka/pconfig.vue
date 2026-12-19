<template>
  <div class="app-container">
    <el-select v-model="services" multiple placeholder="选择需要自动发现的KAFKA组" filterable collapse-tags clearable
      style="width: 320px" class="filter-item">
      <el-option v-for="item in services_list" :key="item" :label="item" :value="item" />
    </el-select>&nbsp;&nbsp;
    <el-radio-group v-model="sd_type" class="filter-item" style="margin-left: 10px;">
      <el-radio-button value="consul">Consul SD</el-radio-button>
      <el-radio-button value="http">HTTP SD</el-radio-button>
    </el-radio-group>
    <el-input v-if="sd_type === 'http'" v-model="sd_host" placeholder="TenSunS IP端口" clearable style="width: 190px;"
      class="filter-item" />&nbsp;&nbsp;
    <el-button class="filter-item" type="primary" :icon="MagicStick" @click="fetchKafkaConfig">
      生成配置
    </el-button>
    <el-button v-clipboard:copy="configs" v-clipboard:success="onCopy" v-clipboard:error="onError" class="filter-item"
      type="warning" :icon="DocumentCopy">
      复制配置
    </el-button>
    <pre v-highlightjs="configs" style="line-height:120%"><code class="yaml yamlcode" /></pre>
  </div>
</template>

<script>
import { getKafkaServicesList, getKafkaConfig } from '@/api/kafka'
import { MagicStick, DocumentCopy } from '@element-plus/icons-vue'
export default {
  data() {
    return {
      MagicStick,
      DocumentCopy,
      listLoading: false,
      services: [],
      services_list: [],
      services_dict: {},
      sd_type: 'http',
      sd_host: '',
      configs: '该功能用于生成Prometheus的JOB配置，生成后请复制到Prometheus配置中：\n\n1. 选择需要同步的账号，Prometheus即可通过Consul自动发现该账号下的所有KAFKA实例。\n\n2. 每个Kafka集群需要单独部署一个kafka_exporter，并在【云KAFKA列表】-【自定义实例】中填写Exporter地址。\n\n3. 看板使用name标签区分Kafka集群，name取自云KAFKA列表或自建KAFKA管理的实例名称。\n\n4. 自建KAFKA管理中的实例会以 selfkafka_exporter 服务出现在列表中。\n\n5. 如使用HTTP SD方式，请选择HTTP SD并填写TenSunS地址，Prometheus无需直连Consul。'
    }
  },
  created() {
    this.fetchKafkaList()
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
    fetchKafkaList() {
      this.listLoading = true
      getKafkaServicesList().then(response => {
        this.services_list = response.services_list || []
        this.services_list.push('selfkafka_exporter')
        this.listLoading = false
      })
    },
    fetchKafkaConfig() {
      if (!this.services.length) {
        this.$message.warning('请先选择需要生成配置的服务')
        return
      }
      this.listLoading = true
      this.services_dict.services_list = this.services
      this.services_dict.sd_type = this.sd_type
      this.services_dict.sd_host = this.sd_host
      getKafkaConfig(this.services_dict).then(response => {
        this.configs = response.configs
        this.listLoading = false
      })
    }
  }
}
</script>
<style>
.yamlcode {
  font-family: 'Consolas';
}

pre {
  max-height: 640px;
  white-space: pre-wrap;
  overflow: auto;
}
</style>
