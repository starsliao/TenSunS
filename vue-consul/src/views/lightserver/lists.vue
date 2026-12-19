<template>
  <div class="app-container">
    <el-select v-model="joblightserver_name" placeholder="请选择需要查询的云轻量服务器列表" filterable collapse-tags clearable style="width: 350px" class="filter-item" @change="fetchLightserver(joblightserver_name)">
      <el-option v-for="item in joblightserver_list" :key="item" :label="item" :value="item" />
    </el-select>
    <el-checkbox v-model="checked" style="margin-left: 10px;" label="仅显示修改过的" border @change="cstLightserverList(joblightserver_name,checked)" />
    <el-tooltip effect="light" content="刷新当前轻量服务器列表" placement="top">
      <el-button class="filter-item" style="margin-left: 10px;" type="primary" :icon="Refresh" circle @click="fetchLightserver(joblightserver_name)" />
    </el-tooltip>
    <div style="float: right;margin-left: 10px;">
      <el-input v-model="iname" :prefix-icon="Search" placeholder="请输入名称、实例或实例ID进行筛选" clearable style="width: 300px" class="filter-item" />
    </div>
    <el-dialog title="自定义实例信息" v-model="dialogFormVisible" width="45%">
      <el-form ref="dataForm" :model="cst_lightserver" label-position="right" label-width="auto" style="width: 90%; margin-left: 20px;">
        <el-form-item label="自定义端口">
          <el-switch v-model="cst_lightserver.portswitch" />
        </el-form-item>
        <el-form-item v-if="cst_lightserver.portswitch" required label="端口：">
          <el-input v-model="cst_lightserver.port" />
        </el-form-item>
        <el-form-item label="自定义IP">
          <el-switch v-model="cst_lightserver.ipswitch" />
        </el-form-item>
        <el-form-item v-if="cst_lightserver.ipswitch" required label="IP：">
          <el-input v-model="cst_lightserver.ip" />
        </el-form-item>
        <font size="3px" color="#ff0000">如需恢复同步该实例的IP端口信息，请关闭开启的自定义选项后，再同步一次所属数据源。</font>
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
      <el-table-column prop="instance" label="实例" sortable align="center" min-width="180" class-name="col-instance">
        <template #default="{row}">
          <span style="font-weight:bold">{{ row.instance }} </span>
          <el-tooltip style="diaplay:inline" effect="dark" placement="top">
            <template #content>
              <div> IP：{{ row.ip }}</div>
            </template>
            <el-icon><InfoFilled /></el-icon>
          </el-tooltip>
        </template>
      </el-table-column>
      <el-table-column prop="publicip" label="公网IP" sortable align="center" width="130" show-overflow-tooltip />
      <el-table-column prop="os" label="操作系统" sortable align="center" width="100" />
      <el-table-column prop="cpu" label="CPU" sortable align="center" width="100" show-overflow-tooltip />
      <el-table-column prop="mem" label="内存" sortable align="center" width="90" />
      <el-table-column prop="statustext" label="状态" sortable align="center" width="90" />
      <el-table-column prop="exp" label="到期日" sortable align="center" min-width="120" class-name="col-date" />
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
import { getResList, getJobLightserver, postCstLightserver, getCstLightserverConfig, getCstLightserverList } from '@/api/lightserver'
import { Refresh, Search } from '@element-plus/icons-vue'
export default {
  data() {
    return {
      Refresh,
      Search,
      listLoading: false,
      dialogFormVisible: false,
      checked: false,
      joblightserver_name: '',
      iname: '',
      joblightserver_list: [],
      lightserver_list: [],
      cst_lightserver: { iid: '', portswitch: false, ipswitch: false, port: '', ip: '' }
    }
  },
  computed: {
    filteredList() {
      const keyword = (this.iname || '').toLowerCase()
      if (!keyword) return this.lightserver_list
      return this.lightserver_list.filter(data =>
        (data.name || '').toLowerCase().includes(keyword) ||
        (data.instance || '').toLowerCase().includes(keyword) ||
        (data.iid || '').toLowerCase().includes(keyword))
    }
  },
  created() {
    getJobLightserver().then(response => {
      this.joblightserver_list = response.joblightserver || []
      if (this.$route.query.job_id) {
        this.fetchLightserver(this.$route.query.job_id)
      } else if (this.joblightserver_list.length > 0) {
        this.joblightserver_name = this.joblightserver_list[0]
        this.fetchLightserver(this.joblightserver_name)
      } else {
        this.lightserver_list = []
      }
    })
  },
  mounted() {
    if (this.$route.query.job_id) {
      this.joblightserver_name = this.$route.query.job_id
    }
  },
  methods: {
    cstLightserverList(joblightserver_name, checked) {
      this.listLoading = true
      getCstLightserverList(joblightserver_name, checked).then(response => {
        this.lightserver_list = response.res_list || []
        this.listLoading = false
      })
    },
    handleUpdate(iid) {
      this.listLoading = true
      this.dialogFormVisible = true
      getCstLightserverConfig(iid).then(response => {
        const config = response.cst_lightserver || {}
        this.cst_lightserver = {
          iid: config.iid !== undefined ? config.iid : iid,
          portswitch: !!config.portswitch,
          ipswitch: !!config.ipswitch,
          port: config.port !== undefined && config.port !== null ? config.port : '',
          ip: config.ip !== undefined && config.ip !== null ? config.ip : ''
        }
        this.listLoading = false
        this.dialogFormVisible = true
      })
    },
    createData() {
      this.$refs['dataForm'].validate((valid) => {
        if (valid) {
          this.dialogFormVisible = false
          this.listLoading = true
          postCstLightserver(this.cst_lightserver).then(response => {
            this.fetchLightserver(this.joblightserver_name)
            this.$message({
              message: response.data,
              type: 'success'
            })
          })
        }
      })
    },
    fetchJobLightserver() {
      getJobLightserver().then(response => {
        this.joblightserver_list = response.joblightserver || []
      })
    },
    fetchLightserver(job_id) {
      this.checked = false
      this.listLoading = true
      getResList(job_id).then(response => {
        this.lightserver_list = response.res_list || []
        this.listLoading = false
      })
    }
  }
}
</script>