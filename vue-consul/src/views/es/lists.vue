<template>
  <div class="app-container">
    <el-select v-model="jobes_name" placeholder="请选择需要查询的云ES列表" filterable collapse-tags clearable style="width: 350px" class="filter-item" @change="fetchEs(jobes_name)">
      <el-option v-for="item in jobes_list" :key="item" :label="item" :value="item" />
    </el-select>
    <el-checkbox v-model="checked" style="margin-left: 10px;" label="仅显示修改过的" border @change="cstEsList(jobes_name,checked)" />
    <el-tooltip effect="light" content="刷新当前ES列表" placement="top">
      <el-button class="filter-item" style="margin-left: 10px;" type="primary" :icon="Refresh" circle @click="fetchEs(jobes_name)" />
    </el-tooltip>
    <div style="float: right;margin-left: 10px;">
      <el-input v-model="iname" :prefix-icon="Search" placeholder="请输入名称、实例或实例ID进行筛选" clearable style="width: 300px" class="filter-item" />
    </div>
    <el-dialog title="自定义实例信息" v-model="dialogFormVisible" width="45%">
      <el-form ref="dataForm" :model="cst_es" label-position="right" label-width="auto" style="width: 90%; margin-left: 20px;">
        <el-form-item label="自定义端口">
          <el-switch v-model="cst_es.portswitch" />
        </el-form-item>
        <el-form-item v-if="cst_es.portswitch" required label="端口：">
          <el-input v-model="cst_es.port" />
        </el-form-item>
        <el-form-item label="自定义IP">
          <el-switch v-model="cst_es.ipswitch" />
        </el-form-item>
        <el-form-item v-if="cst_es.ipswitch" required label="IP：">
          <el-input v-model="cst_es.ip" />
        </el-form-item>
        <el-form-item label="自定义Exporter地址">
          <el-switch v-model="cst_es.exporterswitch" />
        </el-form-item>
        <el-form-item v-if="cst_es.exporterswitch" required label="Exporter：">
          <el-input v-model="cst_es.exporter" placeholder="例如：10.0.0.26:9114" />
        </el-form-item>
        <font size="3px" color="#ff0000">如需恢复同步该实例的IP端口信息，请关闭开启的自定义选项后，再同步一次所属数据源。<br>
          每个ES集群需单独部署一个elasticsearch_exporter，并在此填写Exporter地址，Prometheus会通过Consul自动发现。</font>
      </el-form>
      <template #footer>
        <div class="dialog-footer">
          <el-button @click="dialogFormVisible = false">
            取消
          </el-button>
          <el-button type="primary" @click="createData">
            确认
          </el-button>
        </div>
      </template>
    </el-dialog>

    <el-table
      v-loading="listLoading"
      :data="filteredList"
      :default-sort="{ prop: 'exp', order: 'ascending' }"
      border
      fit
      highlight-current-row
      style="width: 100%;"
    >
      <el-table-column type="index" align="center" width="60" class-name="col-index" />
      <el-table-column prop="group" label="分组" sortable align="center" width="150" show-overflow-tooltip />
      <el-table-column prop="name" label="名称" sortable align="center" width="180" show-overflow-tooltip />
      <el-table-column prop="instance" label="实例" sortable align="center" min-width="360" class-name="col-instance">
        <template #default="{row}">
          <span style="font-weight:bold">{{ row.instance }} </span>
          <el-tooltip style="diaplay:inline" effect="dark" placement="top">
            <template #content>
              <div> IP：{{ row.ip }}<br>VPC：{{ row.vpc }}<br>子网：{{ row.subnet }}<br>Kibana：{{ row.kibana }}<br>节点规格：{{ row.nodetype }}<br>部署模式：{{ row.deploy }}</div>
            </template>
            <el-icon><InfoFilled /></el-icon>
          </el-tooltip>
        </template>
      </el-table-column>
      <el-table-column prop="exporter" label="Exporter" sortable align="center" width="140" show-overflow-tooltip />
      <el-table-column prop="ver" label="版本" sortable align="center" width="80" />
      <el-table-column prop="cpu" label="CPU" sortable align="center" width="80" />
      <el-table-column prop="mem" label="内存" sortable align="center" width="80" />
      <el-table-column prop="disk" label="磁盘" sortable align="center" width="80" />
      <el-table-column prop="nodenum" label="节点数" sortable align="center" width="80" />
      <el-table-column prop="itype" label="类型" sortable align="center" width="100" show-overflow-tooltip />
      <el-table-column prop="exp" label="到期日" sortable align="center" min-width="120" class-name="col-date" />
      <el-table-column prop="statustext" label="状态" sortable align="center" width="90" />
      <el-table-column prop="iid" label="实例ID" sortable align="center" width="150" show-overflow-tooltip />
      <el-table-column label="操作" align="center" width="120" class-name="small-padding fixed-width">
        <template #default="{row}">
          <el-button type="primary" size="small" @click="handleUpdate(row.iid)">
            自定义实例
          </el-button>
        </template>
      </el-table-column>
    </el-table>
  </div>
</template>

<script>
import { getResList, getJobEs, postCstEs, getCstEsConfig, getCstEsList } from '@/api/es'
import { Refresh, Search } from '@element-plus/icons-vue'
export default {
  data() {
    return {
      Refresh,
      Search,
      listLoading: false,
      dialogFormVisible: false,
      checked: false,
      jobes_name: '',
      iname: '',
      jobes_list: [],
      es_list: [],
      cst_es: { iid: '', portswitch: false, ipswitch: false, exporterswitch: false, port: '', ip: '', exporter: '' }
    }
  },
  computed: {
    filteredList() {
      const keyword = (this.iname || '').toLowerCase()
      if (!keyword) return this.es_list
      return this.es_list.filter(data =>
        (data.name || '').toLowerCase().includes(keyword) ||
        (data.instance || '').toLowerCase().includes(keyword) ||
        (data.iid || '').toLowerCase().includes(keyword))
    }
  },
  created() {
    getJobEs().then(response => {
      this.jobes_list = response.jobes
      if (this.$route.query.job_id) {
        this.fetchEs(this.$route.query.job_id)
      } else if (this.jobes_list.length > 0) {
        this.jobes_name = this.jobes_list[0]
        this.fetchEs(this.jobes_name)
      } else {
        this.es_list = []
      }
    })
  },
  mounted() {
    if (this.$route.query.job_id) {
      this.jobes_name = this.$route.query.job_id
    }
  },
  methods: {
    cstEsList(jobes_name, checked) {
      this.listLoading = true
      getCstEsList(jobes_name, checked).then(response => {
        this.es_list = response.res_list || []
        this.listLoading = false
      })
    },
    handleUpdate(iid) {
      this.listLoading = true
      this.dialogFormVisible = true
      getCstEsConfig(iid).then(response => {
        this.cst_es = response.cst_es
        this.listLoading = false
        this.dialogFormVisible = true
      })
    },
    createData() {
      this.$refs['dataForm'].validate((valid) => {
        if (valid) {
          this.dialogFormVisible = false
          this.listLoading = true
          postCstEs(this.cst_es).then(response => {
            this.fetchEs(this.jobes_name)
            this.$message({
              message: response.data,
              type: 'success'
            })
          })
        }
      })
    },
    fetchJobEs() {
      getJobEs().then(response => {
        this.jobes_list = response.jobes
      })
    },
    fetchEs(job_id) {
      this.checked = false
      this.listLoading = true
      getResList(job_id).then(response => {
        this.es_list = response.res_list || []
        this.listLoading = false
      })
    }
  }
}
</script>
