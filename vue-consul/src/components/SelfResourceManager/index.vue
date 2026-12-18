<template>
  <div class="app-container">
    <div class="filter-container" style="flex: 1;display: flex;align-items: center;height: 50px;">
      <el-select v-model="listQuery.vendor" placeholder="机房/公司" clearable collapse-tags style="width: 150px" class="filter-item">
        <el-option v-for="item in vendor_list" :key="item" :label="item" :value="item" />
      </el-select>
      <el-select v-model="listQuery.account" placeholder="租户/部门" clearable style="width: 150px" class="filter-item">
        <el-option v-for="item in account_list" :key="item" :label="item" :value="item" />
      </el-select>
      <el-select v-model="listQuery.region" filterable placeholder="区域/项目" clearable style="width: 150px" class="filter-item">
        <el-option v-for="item in region_list" :key="item" :label="item" :value="item" />
      </el-select>
      <el-select v-model="listQuery.group" filterable placeholder="分组/环境" clearable style="width: 120px" class="filter-item">
        <el-option v-for="item in group_list" :key="item" :label="item" :value="item" />
      </el-select>
      <el-tooltip effect="light" content="点击清空查询条件" placement="top">
        <el-button class="filter-item" style="margin-left: 10px;" type="primary" :icon="Refresh" circle @click="handleReset" />
      </el-tooltip>
      <el-button class="filter-item" type="primary" :icon="Edit" @click="handleCreate">
        新增
      </el-button>
      <el-button v-waves :loading="downloadLoading" class="filter-item" type="success" :icon="Download" @click="handleDownload">
        导出
      </el-button>
      <el-upload
        style="margin-right: 9px;"
        class="upload-demo"
        :action="uploadAction"
        :headers="myHeaders"
        :on-success="success"
        :on-error="error"
        accept=".xlsx, .csv"
        :before-upload="handleBeforeUpload"
        :show-file-list="false"
        :multiple="false"
      >
        <el-tooltip effect="light" content="点击【导出】可获取导入模板" placement="top">
          <el-button v-waves style="margin-left: 9px;margin-top: 0px;" :loading="downloadLoading" class="filter-item" type="warning" :icon="Upload">
            导入
          </el-button>
        </el-tooltip>
      </el-upload>
      <el-button class="filter-item" type="danger" :icon="Delete" @click="handleDelAll">
        批量删除
      </el-button>
      <div style="float: right;margin-left: 9px;">
        <el-input v-model="iname" :prefix-icon="Search" placeholder="请输入名称或实例进行筛选" clearable style="width:180px" class="filter-item" @input="inameFilter(iname)" />
      </div>
    </div>

    <el-table
      v-loading="listLoading"
      :data="filteredList"
      border
      fit
      highlight-current-row
      style="width: 100%;"
      @selection-change="handleSelectionChange"
    >
      <el-table-column type="selection" align="center" width="35" />
      <el-table-column label="ID" align="center" width="40px">
        <template #default="scope">
          <span>{{ scope.$index+1 }}</span>
        </template>
      </el-table-column>
      <el-table-column prop="vendor" label="机房/公司" sortable align="center">
        <template #default="{row}">
          <span>{{ row.vendor }}</span>
        </template>
      </el-table-column>
      <el-table-column prop="account" label="租户/部门" sortable align="center">
        <template #default="{row}">
          <span>{{ row.account }}</span>
        </template>
      </el-table-column>
      <el-table-column prop="region" label="区域/项目" sortable align="center" show-overflow-tooltip>
        <template #default="{row}">
          <span>{{ row.region }}</span>
        </template>
      </el-table-column>
      <el-table-column prop="group" label="分组/环境" sortable align="center">
        <template #default="{row}">
          <span>{{ row.group }}</span>
        </template>
      </el-table-column>
      <el-table-column prop="name" label="名称" sortable align="center" show-overflow-tooltip>
        <template #default="{row}">
          <span>{{ row.name }}</span>
        </template>
      </el-table-column>
      <el-table-column prop="instance" label="实例" sortable align="center" width="160" show-overflow-tooltip>
        <template #default="{row}">
          <span>{{ row.instance }}</span>
        </template>
      </el-table-column>
      <!-- 资源类型的专属字段：主机类是一个「系统」列，Kafka / ES 是「版本」「Exporter」两列 -->
      <el-table-column
        v-for="field in extraColumns"
        :key="field.prop"
        :prop="field.prop"
        :label="field.label"
        :width="field.width"
        sortable
        align="center"
        :show-overflow-tooltip="field.tooltip"
      >
        <template #default="{row}">
          <span>{{ row[field.prop] }}</span>
        </template>
      </el-table-column>
      <el-table-column label="操作" align="center" width="160" class-name="small-padding fixed-width">
        <template #default="{row}">
          <el-button type="primary" size="small" @click="handleUpdate(row)">
            编辑
          </el-button>
          <el-button size="small" type="danger" @click="handleDelete(row)">
            删除
          </el-button>
        </template>
      </el-table-column>
    </el-table>

    <pagination v-show="total>0" :total="total" v-model:page="listQuery.page" v-model:limit="listQuery.limit" @pagination="handleFilter" />

    <el-dialog :title="textMap[dialogStatus]" v-model="dialogFormVisible" width="37%">
      <el-form :rules="rules" :model="temp" label-position="right" label-width="auto" style="width: 90%; margin-left: 20px;">
        <font size="3px" color="#ff0000">【注意：前5个字段组合后需唯一，重复会覆盖已有监控项!】</font>
        <el-form-item label="机房/公司" prop="vendor">
          <el-autocomplete v-model="temp.vendor" :fetch-suggestions="Sugg_vendor" placeholder="优先选择" clearable class="filter-item" />
        </el-form-item>
        <el-form-item label="租户/部门" prop="account">
          <el-autocomplete v-model="temp.account" :fetch-suggestions="Sugg_account" placeholder="优先选择" clearable class="filter-item" />
        </el-form-item>
        <el-form-item label="区域/项目" prop="region">
          <el-autocomplete v-model="temp.region" :fetch-suggestions="Sugg_region" placeholder="优先选择" clearable class="filter-item" />
        </el-form-item>
        <el-form-item label="分组/环境" prop="group">
          <el-autocomplete v-model="temp.group" :fetch-suggestions="Sugg_group" placeholder="优先选择" clearable class="filter-item" />
        </el-form-item>
        <!-- 内联表单：名称、资源类型的专属字段、IP、端口 -->
        <el-form ref="dataForm" :inline="true" :rules="rules" :model="temp" class="demo-form-inline" label-position="right" label-width="50px">
          <el-form-item label="名称" prop="name">
            <el-input v-model="temp.name" placeholder="请输入" clearable />
          </el-form-item>

          <!-- 主机类资源（主机 / MySQL / Redis）：「系统」下拉，切换时端口跟着变 -->
          <el-form-item v-if="osField" :label="osField.formLabel" prop="os">
            <el-select v-model="temp.os" placeholder="请选择" style="width: 130px;" @change="temp.port=osport[temp.os]">
              <el-option label="linux" value="linux" />
              <el-option label="windows" value="windows" />
            </el-select>
          </el-form-item>

          <!-- Kafka / ES：版本与 Exporter 是两个输入框 -->
          <el-form-item v-if="verField" :label="verField.label" prop="ver">
            <el-input v-model="temp.ver" :placeholder="verField.placeholder" clearable style="width: 130px;" />
          </el-form-item>
          <el-form-item v-if="exporterField" :label="exporterField.label" prop="exporter">
            <el-input v-model="temp.exporter" :placeholder="exporterField.placeholder" clearable style="width: 180px;" />
          </el-form-item>

          <el-form-item label="IP" prop="ip">
            <el-input v-model="temp.ip" placeholder="请输入" clearable />
          </el-form-item>
          <el-form-item label="端口" prop="port">
            <el-input v-model="temp.port" placeholder="请输入" clearable style="width: 130px;" />
          </el-form-item>
        </el-form>
      </el-form>
      <template #footer>
        <div class="dialog-footer">
          <el-button v-if="dialogStatus==='create'" type="primary" @click="createAndNew">
            确认并新增
          </el-button>
          <el-button @click="dialogFormVisible = false">
            取消
          </el-button>
          <el-button type="primary" @click="dialogStatus==='create'?createData():updateData()">
            确认
          </el-button>
        </div>
      </template>
    </el-dialog>

  </div>
</template>

<script>
import waves from '@/directive/waves'
import Pagination from '@/components/Pagination'
import { Refresh, Edit, Download, Upload, Delete, Search } from '@element-plus/icons-vue'

/**
 * 自建资源管理页面（自建主机 / MySQL / Redis / Kafka / Elasticsearch 共用）。
 *
 * 五个页面原本是复制粘贴的同一份代码（各 600 多行，彼此只差十几到几十行），
 * 现在把公共部分放在这里，差异通过 prop config 描述。各页面的用法见 views/<类型>/self.vue。
 *
 * config 的字段：
 *   api           必填。该资源的接口模块（@/api/selfxxx），需要导出
 *                 getAllList / getAllInfo / addService / updateService / delService
 *   uploadAction  必填。导入文件的上传地址
 *   exportFile    必填。导出 Excel 的文件名（不含扩展名）
 *   exportHeader  必填。导出 Excel 的表头；与 extraColumns 的顺序要和导出的列对应
 *   extraColumns  表格里「实例」列之后、「操作」列之前要显示的资源专属列
 *   osField       主机类资源使用：{ label: 表格列标题, formLabel: 表单里的标题 }
 *   osport        主机类资源使用：{ linux: 端口, windows: 端口 }，切换系统时端口跟着变
 *   verField      Kafka / ES 使用：{ label, placeholder }
 *   exporterField Kafka / ES 使用：{ label, placeholder }，并且会校验必须是 IP:端口
 *   defaultPort   Kafka / ES 使用：新增时的默认端口（主机类资源的默认端口取 osport.linux）
 */
export default {
  name: 'SelfResourceManager',
  components: { Pagination },
  directives: { waves },
  props: {
    config: {
      type: Object,
      required: true,
      validator: config => {
        const required = ['api', 'uploadAction', 'exportFile', 'exportHeader']
        const missing = required.filter(key => config[key] === undefined || config[key] === null)
        if (missing.length) {
          console.error(`[SelfResourceManager] config 缺少字段: ${missing.join(', ')}`)
          return false
        }
        const hostStyle = Boolean(config.osField)
        const verStyle = Boolean(config.verField)
        if (hostStyle === verStyle) {
          // 两种形态必须二选一：要么 osField（主机类），要么 verField + exporterField（Kafka / ES）
          console.error('[SelfResourceManager] config 需要 osField（主机类资源）或 verField + exporterField（Kafka / ES）其中之一')
          return false
        }
        if (verStyle && (!config.exporterField || !config.defaultPort)) {
          console.error('[SelfResourceManager] 使用 verField 时还需要 exporterField 与 defaultPort')
          return false
        }
        if (hostStyle && !config.osport) {
          console.error('[SelfResourceManager] 使用 osField 时还需要 osport')
          return false
        }
        return true
      }
    }
  },
  data() {
    const validateInput = (rule, value, callback) => {
      if (!this.checkSpecialKey(value)) {
        callback(new Error('不能含有空格或 [ ]`~!#$^&*=|"{}\':;?\\'))
      } else {
        callback()
      }
    }
    // Kafka / ES 的 Exporter 地址必须是 IP:端口；IP 部分同样不能含特殊字符（冒号除外）
    const validateExporter = (rule, value, callback) => {
      if (!value || value.indexOf(':') === -1) {
        callback(new Error('请输入Exporter的IP:端口'))
      } else if (!this.checkSpecialKey(value.replace(/:/g, ''))) {
        callback(new Error('不能含有空格或 [ ]`~!#$^&*=|"{}\':;?\\'))
      } else {
        callback()
      }
    }
    const config = this.config
    const hostStyle = Boolean(config.osField)

    // 资源专属字段在表单里的初始值、校验规则
    const extraTemp = hostStyle ? { os: '' } : { ver: '', exporter: '' }
    const requiredWithInputCheck = [{ required: true, message: '此为必填项', trigger: 'change' },
      { validator: validateInput, trigger: ['blur', 'change'] }]
    const extraRules = hostStyle
      ? { os: requiredWithInputCheck }
      : {
        ver: requiredWithInputCheck,
        exporter: [{ required: true, message: '此为必填项', trigger: 'change' },
          { validator: validateExporter, trigger: ['blur', 'change'] }]
      }

    return {
      Refresh,
      Edit,
      Download,
      Upload,
      Delete,
      Search,
      myHeaders: { Authorization: this.$store.getters.token },
      all_list: [],
      pall_list: [],
      iname: '',
      total: 0,
      listLoading: true,
      listQuery: {
        page: 1,
        limit: 30,
        vendor: '',
        account: '',
        region: '',
        group: ''
      },
      value_vendor: [],
      value_account: [],
      value_region: [],
      value_group: [],
      vendor_list: [],
      account_list: [],
      group_list: [],
      region_list: [],
      multipleSelection: [],
      del_dict: {},
      temp: {
        vendor: '',
        account: '',
        region: '',
        group: '',
        name: '',
        ...extraTemp,
        ip: '',
        port: ''
      },
      dialogFormVisible: false,
      dialogStatus: '',
      textMap: {
        update: '更新',
        create: '创建'
      },
      rules: {
        vendor: requiredWithInputCheck,
        account: requiredWithInputCheck,
        region: requiredWithInputCheck,
        group: requiredWithInputCheck,
        name: requiredWithInputCheck,
        ip: requiredWithInputCheck,
        port: requiredWithInputCheck,
        ...extraRules
      },
      downloadLoading: false
    }
  },
  computed: {
    uploadAction() {
      return this.config.uploadAction
    },
    extraColumns() {
      const config = this.config
      if (config.osField) {
        return [{ prop: 'os', label: config.osField.label, width: '80' }]
      }
      return [
        { prop: 'ver', label: config.verField.label, width: '90' },
        { prop: 'exporter', label: config.exporterField.label, width: '150', tooltip: true }
      ]
    },
    osField() {
      return this.config.osField
    },
    osport() {
      // 主机类资源才有；Kafka / ES 页面不使用它（返回 undefined，与原来的页面一致）
      return this.config.osport
    },
    verField() {
      return this.config.verField
    },
    exporterField() {
      return this.config.exporterField
    },
    filteredList() {
      if (!this.iname) return this.all_list
      const keyword = this.iname.toLowerCase()
      return this.all_list.filter(data =>
        data.name.toLowerCase().includes(keyword) ||
        data.instance.toLowerCase().includes(keyword))
    },
    cvendor() {
      return this.listQuery.vendor
    },
    caccount() {
      return this.listQuery.account
    },
    cregion() {
      return this.listQuery.region
    },
    cgroup() {
      return this.listQuery.group
    }
  },

  watch: {
    cvendor(new_vendor) {
      this.fetchList(new_vendor, this.listQuery.account, this.listQuery.region, this.listQuery.group)
    },
    caccount(new_account) {
      this.fetchList(this.listQuery.vendor, new_account, this.listQuery.region, this.listQuery.group)
    },
    cregion(new_region) {
      this.fetchList(this.listQuery.vendor, this.listQuery.account, new_region, this.listQuery.group)
    },
    cgroup(new_group) {
      this.fetchList(this.listQuery.vendor, this.listQuery.account, this.listQuery.region, new_group)
    }
  },

  created() {
    this.fetchData()
  },

  methods: {
    // 新增时的默认值：沿用当前选中的筛选条件；资源专属字段取默认值
    defaultTemp() {
      const config = this.config
      const base = {
        vendor: this.listQuery.vendor,
        account: this.listQuery.account,
        region: this.listQuery.region,
        group: this.listQuery.group
      }
      if (config.osField) {
        return { ...base, os: 'linux', port: config.osport.linux }
      }
      return { ...base, ver: '', exporter: '', port: config.defaultPort }
    },

    handleBeforeUpload(file) {
      const uploadLimit = 5
      const uploadTypes = ['xlsx','csv']
      const filetype = file.name.replace(/.+\./, '')
      const isRightSize = (file.size || 0) / 1024 / 1024 < uploadLimit
      if (!isRightSize) {
        this.$message.error(`文件大小超过${uploadLimit}MB！`)
        return false
      }
      if (uploadTypes.indexOf(filetype.toLowerCase()) === -1) {
        this.$message.warning({
          message: '仅支持上传xlsx和csv格式的文件！'
        })
        return false
      }
      return true
    },
    success(response) {
      if (response.code === 20000) {
        this.fetchData()
        this.$message({
          message: response.data,
          type: 'success'
        })
      } else {
        this.$message({
          message: response.data,
          type: 'error'
        })
      }
    },
    error(response) {
      if (response.code === 50000) {
        this.$message({
          message: response.data,
          type: 'error'
        })
      }
    },
    inameFilter(iname) {
      if (iname === '') {
        this.handleFilter()
      } else {
        this.total = 0
        this.all_list = this.pall_list
      }
    },
    handleFilter() {
      this.total = this.pall_list.length
      this.all_list = this.pall_list.slice(0 + this.listQuery.limit * (this.listQuery.page - 1), this.listQuery.limit + this.listQuery.limit * (this.listQuery.page - 1))
    },
    handleSelectionChange(val) {
      this.multipleSelection = val
    },
    checkSpecialKey(str) {
      const specialKey = '[]`~!#$^&*=|{}\'":;? \\'
      for (let i = 0; i < str.length; i++) {
        if (specialKey.indexOf(str.substr(i, 1)) !== -1) {
          return false
        }
      }
      return true
    },
    fetchData() {
      this.listLoading = true
      this.config.api.getAllInfo().then(response => {
        this.all_list = response.all_list
        this.vendor_list = response.vendor_list
        this.account_list = response.account_list
        this.region_list = response.region_list
        this.group_list = response.group_list
        this.listLoading = false
        this.xvendor = this.load_vendor()
        this.xaccount = this.load_account()
        this.xregion = this.load_region()
        this.xgroup = this.load_group()
        this.pall_list = response.all_list
        this.handleFilter()
      })
    },
    fetchList(vendor, account, region, group) {
      this.listLoading = true
      this.config.api.getAllList(vendor, account, region, group).then(response => {
        this.all_list = response.all_list
        this.listLoading = false
        this.vendor_list = response.vendor_list
        this.account_list = response.account_list
        this.region_list = response.region_list
        this.group_list = response.group_list
        this.listQuery.page = 1
        this.pall_list = response.all_list
        this.handleFilter()
      })
    },
    resetTemp() {
      this.temp = {}
    },

    handleCreate() {
      this.resetTemp()
      this.temp = Object.assign({}, this.temp, this.defaultTemp())
      this.dialogStatus = 'create'
      this.dialogFormVisible = true
      this.$nextTick(() => {
        this.$refs['dataForm'].clearValidate()
      })
    },
    createData() {
      this.$refs['dataForm'].validate((valid) => {
        if (valid) {
          this.config.api.addService(this.temp).then(response => {
            this.temp.instance = this.temp.ip + ':' + this.temp.port
            this.all_list.unshift(this.temp)
            this.dialogFormVisible = false
            this.$message({
              message: response.data,
              type: 'success'
            })
          })
        }
      })
    },
    createAndNew() {
      this.$refs['dataForm'].validate((valid) => {
        if (valid) {
          this.config.api.addService(this.temp).then(response => {
            this.temp.instance = this.temp.ip + ':' + this.temp.port
            this.all_list.unshift(this.temp)
            this.dialogFormVisible = false
            this.$message({
              message: response.data,
              type: 'success'
            })
            // 沿用前 4 个字段，资源专属字段恢复默认值
            const newtemp = {
              vendor: this.temp.vendor,
              account: this.temp.account,
              region: this.temp.region,
              group: this.temp.group
            }
            if (this.osField) {
              Object.assign(newtemp, { os: 'linux', port: this.osport.linux })
            } else {
              Object.assign(newtemp, { ver: '', exporter: '', port: this.config.defaultPort })
            }
            this.resetTemp()
            this.temp = Object.assign({}, this.temp, newtemp)
            this.dialogStatus = 'create'
            this.dialogFormVisible = true
            this.$nextTick(() => {
              this.$refs['dataForm'].clearValidate()
            })
          })
        }
      })
    },
    handleReset() {
      this.listQuery.vendor = ''
      this.listQuery.account = ''
      this.listQuery.region = ''
      this.listQuery.group = ''
    },
    handleUpdate(row) {
      row.ip = row.instance.split(':')[0]
      row.port = row.instance.split(':')[1]
      this.temp = Object.assign({}, row) // copy obj
      this.del_dict = row
      this.dialogStatus = 'update'
      this.dialogFormVisible = true
      this.$nextTick(() => {
        this.$refs['dataForm'].clearValidate()
      })
    },
    updateData() {
      this.$refs['dataForm'].validate((valid) => {
        if (valid) {
          const up_dict = Object.assign({}, this.temp)
          this.config.api.updateService(this.del_dict, up_dict).then(response => {
            this.dialogFormVisible = false
            this.$message({
              message: response.data,
              type: 'success'
            })
            up_dict.instance = up_dict.ip + ':' + up_dict.port
            this.all_list.splice(this.all_list.indexOf(this.del_dict), 1, up_dict)
          })
        }
      })
    },
    handleDelete(row) {
      this.$confirm('此操作将删除【' + row.group + '：' + row.region + '：' + row.name + '】，是否继续?', '提示', {
        confirmButtonText: '确定',
        cancelButtonText: '取消',
        type: 'warning'
      }).then(() => {
        this.config.api.delService(row).then(response => {
          this.$message({
            message: response.data,
            type: 'success'
          })
          this.all_list.splice(this.all_list.indexOf(row), 1)
        })
      }).catch(() => {
        this.$message({
          type: 'info',
          message: '已取消删除'
        })
      })
    },
    handleDelAll() {
      this.$confirm('此操作将批量删除选中行，是否继续?', '提示', {
        confirmButtonText: '确定',
        cancelButtonText: '取消',
        type: 'warning'
      }).then(() => {
        for (let i = 0; i < this.multipleSelection.length; i++) {
          this.config.api.delService(this.multipleSelection[i]).then(response => {
            this.$message({
              message: response.data,
              type: 'success'
            })
          })
          this.all_list.splice(this.all_list.indexOf(this.multipleSelection[i]), 1)
        }
      }).catch(() => {
        this.$message({
          type: 'info',
          message: '已取消删除'
        })
      })
    },
    handleDownload() {
      this.downloadLoading = true
      import('@/vendor/Export2Excel').then(excel => {
        const config = this.config
        const data = this.formatJson(config.exportHeader.map(column => column.key))
        excel.export_json_to_excel({
          header: config.exportHeader.map(column => column.label),
          data,
          filename: config.exportFile
        })
        this.downloadLoading = false
      })
    },
    formatJson(filterVal) {
      return this.all_list.map(v => filterVal.map(j => {
        return v[j]
      }))
    },
    Sugg_vendor(queryString, cb) {
      var xvendor = this.xvendor
      var results = queryString ? xvendor.filter(this.createFilter(queryString)) : xvendor
      cb(results)
    },
    Sugg_account(queryString, cb) {
      var xaccount = this.xaccount
      var results = queryString ? xaccount.filter(this.createFilter(queryString)) : xaccount
      cb(results)
    },
    Sugg_region(queryString, cb) {
      var xregion = this.xregion
      var results = queryString ? xregion.filter(this.createFilter(queryString)) : xregion
      cb(results)
    },
    Sugg_group(queryString, cb) {
      var xgroup = this.xgroup
      var results = queryString ? xgroup.filter(this.createFilter(queryString)) : xgroup
      cb(results)
    },
    createFilter(queryString) {
      return (restaurant) => {
        return (restaurant.value.toLowerCase().indexOf(queryString.toLowerCase()) === 0)
      }
    },
    load_vendor() {
      for (const x in this.vendor_list) {
        this.value_vendor.push({ 'value': this.vendor_list[x] })
      }
      return this.value_vendor
    },
    load_account() {
      for (const x in this.account_list) {
        this.value_account.push({ 'value': this.account_list[x] })
      }
      return this.value_account
    },
    load_region() {
      for (const x in this.region_list) {
        this.value_region.push({ 'value': this.region_list[x] })
      }
      return this.value_region
    },
    load_group() {
      for (const x in this.group_list) {
        this.value_group.push({ 'value': this.group_list[x] })
      }
      return this.value_group
    }
  }
}
</script>
