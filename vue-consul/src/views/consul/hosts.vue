<template>
  <div class="app-container">
    <el-row :gutter="30" type="flex" class="row-bg" justify="center">
      <el-col :span="8">
        <el-card shadow="always">
          <template #header>
            <div class="clearfix">
              <span><el-button type="primary" :icon="Platform" size="default" circle /> 主机</span>
            </div>
          </template>
          <el-descriptions direction="vertical" :column="2" border>
            <el-descriptions-item v-for="( value, label ) in host" :key="label" :label="label">{{ value }}</el-descriptions-item>
          </el-descriptions>
        </el-card>
      </el-col>
      <el-col :span="8">
        <el-card shadow="always">
          <template #header>
            <div class="clearfix">
              <span><el-button type="success" :icon="Cpu" size="default" circle /> CPU</span>
            </div>
          </template>
          <el-descriptions direction="vertical" :column="2" border>
            <el-descriptions-item v-for="( value, label ) in cpu" :key="label" :label="label">{{ value }}</el-descriptions-item>
          </el-descriptions>
        </el-card>
      </el-col>
    </el-row>
    <br><br>
    <el-row :gutter="30" type="flex" class="row-bg" justify="center">
      <el-col :span="8">
        <el-card shadow="always">
          <template #header>
            <div class="clearfix">
              <span><el-button type="warning" :icon="SetUp" size="default" circle /> 内存</span>
            </div>
          </template>
          <el-descriptions direction="vertical" :column="2" border>
            <el-descriptions-item v-for="( value, label ) in memory" :key="label" :label="label">{{ value }}</el-descriptions-item>
          </el-descriptions>
          <el-progress :text-inside="true" :percentage="pmem" :stroke-width="24" :color="customColorMethod" />
        </el-card>
      </el-col>
      <el-col :span="8">
        <el-card shadow="always">
          <template #header>
            <div class="clearfix">
              <span><el-button type="info" :icon="Coin" size="default" circle /> 磁盘</span>
            </div>
          </template>
          <el-descriptions direction="vertical" :column="3" border>
            <el-descriptions-item v-for="( value, label ) in disk" :key="label" :label="label">{{ value }}</el-descriptions-item>
          </el-descriptions>
          <el-progress :text-inside="true" :percentage="pdisk" :stroke-width="24" :color="customColorMethod" />
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script>
import { getHosts } from '@/api/consul'
import { Platform, Cpu, SetUp, Coin } from '@element-plus/icons-vue'
export default {
  data() {
    return {
      Platform,
      Cpu,
      SetUp,
      Coin,
      listLoading: true,
      host: {},
      cpu: {},
      memory: {},
      disk: {},
      pmem: 0,
      pdisk: 0
    }
  },
  created() {
    this.fetchData()
  },
  methods: {
    customColorMethod(percentage) {
      if (percentage < 40) {
        return '#67C23A'
      } else if (percentage < 80) {
        return '#E6A23C'
      } else {
        return '#F56C6C'
      }
    },
    fetchData() {
      this.listLoading = true
      getHosts().then(response => {
        this.host = response.host
        this.cpu = response.cpu
        this.memory = response.memory
        this.disk = response.disk
        this.pmem = response.pmem
        this.pdisk = response.pdisk
        this.listLoading = false
      })
    }
  }
}
</script>

<style>
  .text {
    font-size: 14px;
  }

  .clearfix {
    font-size: 20px;
  }

  .item {
    margin-bottom: 18px;
  }

  .clearfix:before,
  .clearfix:after {
    display: table;
    content: "";
  }
  .clearfix:after {
    clear: both
  }

  .box-card {
    width: 480px;
  }
</style>
