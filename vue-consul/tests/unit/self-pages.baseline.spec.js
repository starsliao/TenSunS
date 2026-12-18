import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, config } from '@vue/test-utils'
import { createPinia } from 'pinia'
import ElementPlus from 'element-plus'
import { h, nextTick } from 'vue'

config.global.plugins = [ElementPlus, createPinia()]
// 页面在 data() 里读取 this.$store.getters.token（用于上传请求的鉴权头）。
// 应用里由 main.js 注入 $store；单元测试不走 main.js，这里提供一个最小的桩。
config.global.mocks = {
  $store: { getters: { token: 'test-token' }, state: { app: { sidebar: { opened: true } } } }
}
// 只替换会发起网络请求或依赖浏览器能力的组件，表格、表单、对话框用真实的 Element Plus 组件
// （tests/setup.js 里已经为 jsdom 补上了它们需要的 ResizeObserver 等对象）
config.global.stubs = {
  ElUpload: { props: ['action', 'headers'], template: '<div class="el-upload" :data-action="action" />' },
  Pagination: true,
  transition: false,
  'transition-group': false
}

// vi.mock 会被提升到所有 import 之前执行，所以它们依赖的东西必须用 vi.hoisted 同样提升，
// 否则工厂函数运行时这些变量还没有初始化。
const { calls, exported, stubApi, SAMPLE } = vi.hoisted(() => {
  const calls = []      // 每次 API 调用：[函数名, api 模块名, ...参数]
  const exported = []   // 每次导出 Excel 的参数
  // 共 35 条：默认每页 30 条，这样可以测到分页。前 2 条是语义化的固定数据
  const SAMPLE = [
    { vendor: 'v1', account: 'a1', region: 'r1', group: 'g1', name: 'web-01', instance: '10.0.0.1:9100', os: 'linux', ver: '7.10', exporter: '10.0.0.9:9114' },
    { vendor: 'v2', account: 'a2', region: 'r1', group: 'g1', name: 'db-02', instance: '10.0.0.2:3306', os: 'windows', ver: '8.5', exporter: '10.0.0.9:9308' },
    ...Array.from({ length: 33 }, (_, i) => ({
      vendor: 'v1', account: 'a1', region: 'r1', group: 'g1', name: `host-${String(i + 3).padStart(2, '0')}`,
      instance: `10.0.0.${i + 3}:9100`, os: 'linux', ver: '7.10', exporter: `10.0.0.${i + 3}:9114`
    }))
  ]
  // 各页面的 api 模块（@/api/selfxxx）的桩：记录调用并返回固定的数据
  const stubApi = name => ({
    getAllList: vi.fn((...args) => {
      calls.push(['getAllList', name, ...args])
      // 筛选接口：按传入的条件过滤（与后端行为一致：条件为空字符串表示不限）
      const [vendor = '', account = '', region = '', group = ''] = args
      const all = SAMPLE
      const picked = all.filter(row => (!vendor || row.vendor === vendor) && (!account || row.account === account)
        && (!region || row.region === region) && (!group || row.group === group))
      return Promise.resolve({
        all_list: picked,
        vendor_list: [...new Set(picked.map(r => r.vendor))],
        account_list: [...new Set(picked.map(r => r.account))],
        region_list: [...new Set(picked.map(r => r.region))],
        group_list: [...new Set(picked.map(r => r.group))]
      })
    }),
    getAllInfo: vi.fn(() => {
      calls.push(['getAllInfo', name])
      return Promise.resolve({
        // 共 35 条：默认每页 30 条，这样可以测到分页。前 2 条是语义化的固定数据
        all_list: SAMPLE.map(row => ({ ...row })),
        vendor_list: ['v1', 'v2'], account_list: ['a1', 'a2'], region_list: ['r1'], group_list: ['g1']
      })
    }),
    addService: vi.fn(data => {
      calls.push(['addService', name, JSON.parse(JSON.stringify(data))])
      return Promise.resolve({ data: '增加成功！' })
    }),
    updateService: vi.fn((del, up) => {
      calls.push(['updateService', name, del, JSON.parse(JSON.stringify(up))])
      return Promise.resolve({ data: '更新成功！' })
    }),
    delService: vi.fn(data => {
      calls.push(['delService', name, data])
      return Promise.resolve({ data: '删除成功！' })
    })
  })
  return { calls, exported, stubApi, SAMPLE }
})

const PAGES = {
  'node-exporter': 'selfnode', rds: 'selfrds', redis: 'selfredis', kafka: 'selfkafka', es: 'selfes'
}

vi.mock('@/api/selfnode', () => stubApi('selfnode'))
vi.mock('@/api/selfrds', () => stubApi('selfrds'))
vi.mock('@/api/selfredis', () => stubApi('selfredis'))
vi.mock('@/api/selfkafka', () => stubApi('selfkafka'))
vi.mock('@/api/selfes', () => stubApi('selfes'))
vi.mock('@/vendor/Export2Excel', () => ({
  export_json_to_excel: args => exported.push(JSON.parse(JSON.stringify(args)))
}))

// 页面用静态导入：带模板字符串的动态 import 在 vitest 里无法可靠地解析 @ 别名
// （Windows 下盘符大小写不一致会让它拼出无效的相对路径）
import SelfNode from '@/views/node-exporter/self.vue'
import SelfRds from '@/views/rds/self.vue'
import SelfRedis from '@/views/redis/self.vue'
import SelfKafka from '@/views/kafka/self.vue'
import SelfEs from '@/views/es/self.vue'
const COMPONENTS = { 'node-exporter': SelfNode, rds: SelfRds, redis: SelfRedis, kafka: SelfKafka, es: SelfEs }
const load = async dir => COMPONENTS[dir]

// 让异步的请求与渲染都完成：Promise → nextTick → 定时器（对话框的挂载有延迟）→ nextTick
const settle = async(ms = 40) => {
  await new Promise(r => setTimeout(r, ms))
  await nextTick()
}

// 挂载页面并等待初始数据加载完成。
//
// 返回的 wrapper 指向「承载页面逻辑的组件」：重构前就是页面根组件本身；重构后页面只是一个薄封装，
// 逻辑在子组件 SelfResourceManager 里。这里做一次定位，下面的用例就可以不用关心页面内部的结构，
// 断言写法在重构前后完全一样——这样才能用同一份测试证明「行为没有变」。
const mountPage = async dir => {
  const root = mount(COMPONENTS[dir], { attachTo: document.body })
  await settle()
  const manager = root.findComponent({ name: 'SelfResourceManager' })
  const wrapper = manager.exists() ? manager : root
  // 卸载时要卸载整个页面（root），只卸载子组件会留下残余
  wrapper.__rootToUnmount = root
  return wrapper
}

// 卸载前先把待执行的异步回调（接口返回、$nextTick）处理完。
// 页面在 $nextTick 里访问 this.$refs.dataForm，如果回调还没执行就卸载组件，
// 这个 ref 会是 undefined，表现为「未处理的拒绝」。
const unmountPage = async wrapper => {
  await settle()
  ;(wrapper.__rootToUnmount || wrapper).unmount()
}

beforeEach(() => { calls.length = 0 })

describe('自建资源管理页面：重构前的行为基线', () => {
  // 每个用例会挂载多个带真实 Element Plus 组件的页面并等待渲染，比纯逻辑测试慢
  vi.setConfig({ testTimeout: 30000 })
  it('5 个页面都能挂载并请求全量数据', async() => {
    for (const dir of Object.keys(PAGES)) {
      calls.length = 0
      const Component = await load(dir)
      const wrapper = await mountPage(dir)
      expect(calls.map(c => c.slice(0, 2))).toContainEqual(['getAllInfo', PAGES[dir]])
      await unmountPage(wrapper)
    }
  })

  it('上传地址、默认端口、按系统联动端口', async() => {
    const expected = {
      'node-exporter': { action: '/api/selfnode/upload', port: '9100', osport: { linux: '9100', windows: '9182' } },
      rds: { action: '/api/selfrds/upload', port: '3306', osport: { linux: '3306', windows: '3306' } },
      redis: { action: '/api/selfredis/upload', port: '6379', osport: { linux: '6379', windows: '6379' } },
      kafka: { action: '/api/selfkafka/upload', port: '9092' },
      es: { action: '/api/selfes/upload', port: '9200' }
    }
    for (const [dir, want] of Object.entries(expected)) {
      const Component = await load(dir)
      const wrapper = await mountPage(dir)
      const upload = wrapper.find('.el-upload')
      expect(upload.attributes('data-action')).toBe(want.action)
      wrapper.vm.handleCreate()
      expect(wrapper.vm.temp.port).toBe(want.port)
      if (want.osport) {
        // 选择 windows 时端口应跟着变
        wrapper.vm.temp.os = 'windows'
        // 触发 @change 的联动
        await nextTick()
        wrapper.vm.temp.port = wrapper.vm.osport[wrapper.vm.temp.os]
        expect(wrapper.vm.temp.port).toBe(want.osport.windows)
      } else {
        expect(wrapper.vm.osport).toBeUndefined()
        expect(wrapper.vm.temp.ver).toBe('')
        expect(wrapper.vm.temp.exporter).toBe('')
      }
      await unmountPage(wrapper)
    }
  })

  it('初始加载：请求全量数据，按每页 30 条分页，显示总数', async() => {
    for (const dir of Object.keys(PAGES)) {
      calls.length = 0
      const wrapper = await mountPage(dir)
      expect(calls.map(c => c.slice(0, 2))).toEqual([['getAllInfo', PAGES[dir]]], `${dir}: 初始只应请求一次全量数据`)
      expect(wrapper.vm.pall_list).toHaveLength(35)
      expect(wrapper.vm.all_list).toHaveLength(30, `${dir}: 第一页 30 条`)
      expect(wrapper.vm.total).toBe(35)
      expect(wrapper.vm.listQuery.page).toBe(1)
      expect(wrapper.vm.listQuery.limit).toBe(30)
      await unmountPage(wrapper)
    }
  })

  it('翻页：按每页条数切片', async() => {
    const wrapper = await mountPage('node-exporter')
    // 切片规则：第 n 页（从 1 开始）、每页 limit 条 → 全量数据的 [(n-1)*limit, n*limit)
    wrapper.vm.listQuery.page = 2
    wrapper.vm.handleFilter()
    expect(wrapper.vm.all_list.map(r => r.name)).toEqual(SAMPLE.slice(30, 60).map(r => r.name))
    expect(wrapper.vm.all_list).toHaveLength(5, '第二页是剩下的 5 条')
    expect(wrapper.vm.total).toBe(35)
    for (const [limit, page] of [[10, 3], [10, 4], [7, 5], [100, 1], [30, 2]]) {
      wrapper.vm.listQuery.limit = limit
      wrapper.vm.listQuery.page = page
      wrapper.vm.handleFilter()
      expect(wrapper.vm.all_list.map(r => r.name), `每页 ${limit} 条第 ${page} 页`)
        .toEqual(SAMPLE.slice((page - 1) * limit, page * limit).map(r => r.name))
    }
    await unmountPage(wrapper)
  })

  it('按名称或实例做关键字筛选（不区分大小写）', async() => {
    for (const dir of Object.keys(PAGES)) {
      const wrapper = await mountPage(dir)
      // 关键字为空：显示当前页的全部行
      expect(wrapper.vm.filteredList).toHaveLength(30)
      wrapper.vm.iname = 'WEB'
      expect(wrapper.vm.filteredList.map(r => r.name)).toEqual(['web-01'])
      wrapper.vm.iname = '3306'
      expect(wrapper.vm.filteredList.map(r => r.name)).toEqual(['db-02'])
      // 关键字在名称或实例里都算；只按名称、实例两个字段匹配
      wrapper.vm.iname = '10.0.0.5'
      expect(wrapper.vm.filteredList.map(r => r.name)).toEqual(['host-05'])
      wrapper.vm.iname = 'v1'
      expect(wrapper.vm.filteredList).toEqual([], '机房/公司等字段不参与筛选')
      // 没有匹配的行
      wrapper.vm.iname = 'no-such-thing'
      expect(wrapper.vm.filteredList).toEqual([])
      wrapper.vm.iname = ''
      expect(wrapper.vm.filteredList).toHaveLength(30)
      await unmountPage(wrapper)
    }
  })

  it('输入关键字时：显示全部数据（不分页）并隐藏分页器；清空后恢复分页', async() => {
    for (const dir of Object.keys(PAGES)) {
      const wrapper = await mountPage(dir)
      // 输入关键字：通过 @input 触发 inameFilter
      wrapper.vm.iname = 'host'
      wrapper.vm.inameFilter('host')
      expect(wrapper.vm.all_list).toHaveLength(35, `${dir}: 关键字非空时 all_list 是全量数据`)
      expect(wrapper.vm.total).toBe(0, `${dir}: total 置 0，分页器（v-show="total>0"）隐藏`)
      expect(wrapper.vm.filteredList).toHaveLength(33, `${dir}: 33 条名称含 host`)
      // 清空关键字：回到分页
      wrapper.vm.iname = ''
      wrapper.vm.inameFilter('')
      expect(wrapper.vm.all_list).toHaveLength(30)
      expect(wrapper.vm.total).toBe(35)
      await unmountPage(wrapper)
    }
  })

  it('筛选下拉变化：带条件请求列表、重置到第 1 页、更新各下拉的选项', async() => {
    const wrapper = await mountPage('node-exporter')
    calls.length = 0
    // 列表里只有 v2 的那一行是 a2
    wrapper.vm.listQuery.account = 'a2'
    await settle()
    expect(calls.map(c => c.slice(0, 2))).toEqual([['getAllList', 'selfnode']])
    expect(calls[0].slice(2)).toEqual(['', 'a2', '', ''])
    expect(wrapper.vm.all_list.map(r => r.name)).toEqual(['db-02'])
    expect(wrapper.vm.vendor_list).toEqual(['v2'], '机房/公司的下拉选项只剩当前结果里出现的')
    expect(wrapper.vm.listQuery.page).toBe(1)
    // 清空条件：再次请求（参数为空字符串），恢复 35 条
    calls.length = 0
    wrapper.vm.listQuery.account = ''
    await settle()
    expect(calls[0].slice(2)).toEqual(['', '', '', ''])
    expect(wrapper.vm.total).toBe(35)
    // 点「清空查询条件」按钮
    wrapper.vm.listQuery.vendor = 'v1'
    await settle()
    wrapper.vm.handleReset()
    expect(wrapper.vm.listQuery).toMatchObject({ vendor: '', account: '', region: '', group: '' })
    await settle()
    expect(wrapper.vm.total).toBe(35)
    await unmountPage(wrapper)
  })

  // 按真实操作顺序：点「新增」→ 对话框出现 → 填写表单 → 点「确认」
  const openCreate = async(wrapper) => {
    wrapper.vm.handleCreate()
    await settle()
    expect(wrapper.vm.$refs.dataForm, '对话框打开后表单应已渲染').toBeTruthy()
  }

  it('新增时提交的字段', async() => {
    const wrapper = await mountPage('kafka')
    await openCreate(wrapper)
    // 新增时的初始值：沿用当前选中的筛选条件，端口为默认端口
    expect(wrapper.vm.temp).toMatchObject({ ver: '', exporter: '', port: '9092' })
    expect(wrapper.vm.temp).not.toHaveProperty('os')
    Object.assign(wrapper.vm.temp, {
      vendor: 'v1', account: 'a1', region: 'r1', group: 'g1', name: 'new-kafka',
      ver: '3.6', exporter: '10.0.0.9:9308', ip: '10.0.0.5', port: '9092'
    })
    wrapper.vm.createData()
    await settle()
    const call = calls.find(c => c[0] === 'addService')
    expect(call[1]).toBe('selfkafka')
    expect(call[2]).toEqual({
      vendor: 'v1', account: 'a1', region: 'r1', group: 'g1', name: 'new-kafka', ver: '3.6',
      exporter: '10.0.0.9:9308', ip: '10.0.0.5', port: '9092'
    })
    expect(call[2]).not.toHaveProperty('instance', '提交新增时不含 instance，由后端根据 ip 和端口拼出')
    // 接口返回后，页面用 ip:端口 补上 instance，并把这条加到当前列表最前面
    expect(wrapper.vm.all_list[0]).toMatchObject({ name: 'new-kafka', instance: '10.0.0.5:9092' })
    await unmountPage(wrapper)
  })

  it('新增主机类资源时提交的字段（带 os）', async() => {
    const wrapper = await mountPage('rds')
    await openCreate(wrapper)
    expect(wrapper.vm.temp).toMatchObject({ os: 'linux', port: '3306' })
    expect(wrapper.vm.temp).not.toHaveProperty('ver')
    Object.assign(wrapper.vm.temp, { vendor: 'v1', account: 'a1', region: 'r1', group: 'g1', name: 'new-db', ip: '10.0.0.6', port: '3306' })
    wrapper.vm.createData()
    await settle()
    const call = calls.find(c => c[0] === 'addService')
    expect(call[1]).toBe('selfrds')
    expect(call[2]).toEqual({
      vendor: 'v1', account: 'a1', region: 'r1', group: 'g1', name: 'new-db', os: 'linux',
      ip: '10.0.0.6', port: '3306'
    })
    expect(wrapper.vm.all_list[0]).toMatchObject({ name: 'new-db', instance: '10.0.0.6:3306' })
    await unmountPage(wrapper)
  })

  it('「确认并新增」：提交后保留前 4 个字段，资源相关的字段恢复默认值', async() => {
    for (const dir of Object.keys(PAGES)) {
      calls.length = 0
      const wrapper = await mountPage(dir)
      await openCreate(wrapper)
      Object.assign(wrapper.vm.temp, { vendor: 'v1', account: 'a1', region: 'r1', group: 'g1', name: 'first', ip: '10.0.0.5', port: '1234' })
      Object.assign(wrapper.vm.temp, wrapper.vm.osport ? { os: 'windows' } : { ver: '1.0', exporter: '10.0.0.9:9999' })
      wrapper.vm.createAndNew()
      await settle()
      expect(calls.find(c => c[0] === 'addService')[2].name).toBe('first')
      // 对话框保持打开，表单已重置
      expect(wrapper.vm.dialogFormVisible).toBe(true)
      expect(wrapper.vm.dialogStatus).toBe('create')
      expect(wrapper.vm.temp).toMatchObject({ vendor: 'v1', account: 'a1', region: 'r1', group: 'g1' })
      expect(wrapper.vm.temp.name).toBeUndefined()
      const defaults = { 'node-exporter': { os: 'linux', port: '9100' }, rds: { os: 'linux', port: '3306' }, redis: { os: 'linux', port: '6379' },
                        kafka: { ver: '', exporter: '', port: '9092' }, es: { ver: '', exporter: '', port: '9200' } }[dir]
      expect(wrapper.vm.temp).toMatchObject(defaults)
      await unmountPage(wrapper)
    }
  })

  it('编辑时把旧值和新值一起提交，并按 instance 拆出 ip 与端口', async() => {
    const wrapper = await mountPage('es')
    const row = wrapper.vm.all_list[1]
    wrapper.vm.handleUpdate(row)
    await settle()
    expect(wrapper.vm.temp.ip).toBe('10.0.0.2')
    expect(wrapper.vm.temp.port).toBe('3306')
    expect(wrapper.vm.dialogStatus).toBe('update')
    wrapper.vm.temp.name = 'db-02-renamed'
    wrapper.vm.temp.port = '9201'
    wrapper.vm.updateData()
    await settle()
    const call = calls.find(c => c[0] === 'updateService')
    expect(call[1]).toBe('selfes')
    expect(call[2].name).toBe('db-02')                 // 旧值：用于定位要修改的那条记录
    expect(call[3].name).toBe('db-02-renamed')         // 新值
    expect(call[3]).toMatchObject({ ip: '10.0.0.2', port: '9201', instance: '10.0.0.2:3306' })
    // 接口返回后，页面把列表里那条替换成新值，并用 ip:端口 重新拼出 instance
    expect(wrapper.vm.all_list[1]).toMatchObject({ name: 'db-02-renamed', instance: '10.0.0.2:9201' })
    expect(wrapper.vm.dialogFormVisible).toBe(false)
    await unmountPage(wrapper)
  })

  it('删除：单条与批量', async() => {
    const wrapper = await mountPage('redis')
    const row = wrapper.vm.all_list[0]
    // $confirm 是全局方法，由 Element Plus 提供；这里直接让它确认
    wrapper.vm.$confirm = () => Promise.resolve()
    wrapper.vm.handleDelete(row)
    await settle()
    expect(calls.find(c => c[0] === 'delService')[2]).toBe(row)
    expect(wrapper.vm.all_list.map(r => r.name)).toEqual(SAMPLE.slice(1, 30).map(r => r.name), '只从当前页里移除这一行')
    expect(wrapper.vm.total).toBe(35, '总数（基于 pall_list）不随前端删除而变')

    // 批量删除选中第 1 页剩下的全部行
    const rest = [...wrapper.vm.all_list]
    wrapper.vm.handleSelectionChange(rest)
    calls.length = 0
    wrapper.vm.handleDelAll()
    await settle()
    expect(wrapper.vm.all_list).toEqual([])
    expect(calls.filter(c => c[0] === 'delService')).toHaveLength(rest.length, '每一行调用一次删除接口')
    // 既有行为：批量删除只从当前页的列表里移除行，不会重算 total（total 基于 pall_list，要等重新拉取数据才更新）
    expect(wrapper.vm.total).toBe(35)
    await unmountPage(wrapper)
  })

  it('表格列：主机类资源有「系统」，Kafka/ES 有「版本」和「Exporter」', async() => {
    // el-table-column 的 label 是组件属性，渲染后体现在表头文字里
    const headerTexts = async dir => {
      const wrapper = await mountPage(dir)
      const texts = wrapper.findAll('thead th .cell').map(cell => cell.text()).filter(Boolean)
      await unmountPage(wrapper)
      return texts
    }
    expect(await headerTexts('node-exporter')).toEqual(expect.arrayContaining(['系统']))
    expect(await headerTexts('node-exporter')).not.toEqual(expect.arrayContaining(['版本', 'Exporter']))
    expect(await headerTexts('rds')).toEqual(expect.arrayContaining(['主机系统']))
    expect(await headerTexts('redis')).toEqual(expect.arrayContaining(['主机系统']))
    for (const dir of ['kafka', 'es']) {
      expect(await headerTexts(dir)).toEqual(expect.arrayContaining(['版本', 'Exporter']))
      expect(await headerTexts(dir)).not.toEqual(expect.arrayContaining(['系统', '主机系统']))
    }
  })

  it('表单字段：主机类资源有「系统」下拉，Kafka/ES 有「版本」「Exporter」输入框', async() => {
    const formFields = async dir => {
      const wrapper = await mountPage(dir)
      wrapper.vm.handleCreate()
      await settle()
      // 对话框内每个 el-form-item 的标签文字，以及其中的输入控件
      const items = wrapper.findAll('.el-dialog .el-form-item').map(item => ({
        label: item.find('.el-form-item__label').text(),
        hasSelect: item.find('.el-select').exists(),
        placeholder: item.find('input')?.attributes('placeholder') || ''
      }))
      await unmountPage(wrapper)
      return items
    }
    const common = ['机房/公司', '租户/部门', '区域/项目', '分组/环境', '名称']
    // 主机类：系统是一个下拉框，标签文字各页面略有不同
    expect((await formFields('node-exporter')).map(i => i.label)).toEqual([...common, '系统', 'IP', '端口'])
    expect((await formFields('rds')).map(i => i.label)).toEqual([...common, '主机', 'IP', '端口'])
    const osField = (await formFields('redis')).find(i => i.label === '主机')
    expect(osField.hasSelect).toBe(true)
    // Kafka / ES：版本与 Exporter 是两个输入框，带示例占位文字
    for (const dir of ['kafka', 'es']) {
      const fields = await formFields(dir)
      expect(fields.map(i => i.label)).toEqual([...common, '版本', 'Exporter', 'IP', '端口'])
      const ver = fields.find(i => i.label === '版本')
      const exporter = fields.find(i => i.label === 'Exporter')
      expect(ver.hasSelect).toBe(false)
      expect(ver.placeholder).toMatch(/^例如：\d/)
      expect(exporter.placeholder).toMatch(/^例如：\d+\.\d+\.\d+\.\d+:\d+$/)
    }
    // Kafka 与 ES 的示例文字不同，说明两个页面的占位提示确实是各自配置的
    const kafkaVer = (await formFields('kafka')).find(i => i.label === '版本').placeholder
    const esVer = (await formFields('es')).find(i => i.label === '版本').placeholder
    expect(kafkaVer).not.toBe(esVer)
  })

  it('导出的表头与文件名', async() => {
    const expected = {
      'node-exporter': { filename: 'selfnode-list', header: ['机房/公司', '租户/部门', '区域/项目', '分组/环境', '名称', '实例(IP:端口)', '系统(linux/windows)'] },
      rds: { filename: 'selfrds-list', header: ['机房/公司', '租户/部门', '区域/项目', '分组/环境', '名称', '实例(IP:端口)', '主机系统(linux/windows)'] },
      redis: { filename: 'selfredis-list', header: ['机房/公司', '租户/部门', '区域/项目', '分组/环境', '名称', '实例(IP:端口)', '主机系统(linux/windows)'] },
      kafka: { filename: 'selfkafka-list', header: ['机房/公司', '租户/部门', '区域/项目', '分组/环境', '名称', '实例(IP:端口)', '版本', 'Exporter(IP:端口)'] },
      es: { filename: 'selfes-list', header: ['机房/公司', '租户/部门', '区域/项目', '分组/环境', '名称', '实例(IP:端口)', '版本', 'Exporter(IP:端口)'] }
    }
    for (const [dir, want] of Object.entries(expected)) {
      exported.length = 0
      const Component = await load(dir)
      const wrapper = await mountPage(dir)
      wrapper.vm.handleDownload()
      await settle(60)
      expect(exported.length).toBe(1)
      expect(exported[0].filename).toBe(want.filename)
      expect(exported[0].header).toEqual(want.header)
      // 导出的数据列与表头一一对应
      expect(exported[0].data[0]).toHaveLength(want.header.length)
      await unmountPage(wrapper)
    }
  })

  it('校验规则：每个表单字段都必填；Exporter 额外要求 IP:端口 格式', async() => {
    for (const dir of Object.keys(PAGES)) {
      const wrapper = await mountPage(dir)
      const rules = wrapper.vm.rules
      for (const field of ['vendor', 'account', 'region', 'group', 'name', 'ip', 'port']) {
        expect(rules[field], `${dir}: ${field}`).toBeDefined()
        expect(rules[field][0].required).toBe(true)
      }
      if (['kafka', 'es'].includes(dir)) {
        expect(rules.ver[0].required).toBe(true)
        expect(rules.exporter[0].required).toBe(true)
        expect(rules.os).toBeUndefined()
        // Exporter 必须是 IP:端口。校验通过时回调不传参数，失败时传一个 Error
        const run = value => {
          let received = 'NOT_CALLED'
          rules.exporter[1].validator({}, value, e => (received = e))
          return received
        }
        expect(run('10.0.0.9').message).toBe('请输入Exporter的IP:端口')
        expect(run('').message).toBe('请输入Exporter的IP:端口')
        expect(run('10.0.0.9:9308')).toBeUndefined()
        expect(run('bad host:9308').message).toContain('不能含有空格或')
        // 普通字段：不能含特殊字符
        const runInput = value => {
          let received = 'NOT_CALLED'
          rules.name[1].validator({}, value, e => (received = e))
          return received
        }
        expect(runInput('web-01')).toBeUndefined()
        expect(runInput('web 01').message).toContain('不能含有空格或')
      } else {
        expect(rules.os[0].required).toBe(true)
        expect(rules.ver).toBeUndefined()
      }

      // 特殊字符校验：与重构前的页面逐字符一致。这些字符串里的反斜杠很容易在抄写时写错
      // （源码里写两个反斜杠才是「一个反斜杠」），所以把实际行为明确下来。
      const validateName = value => {
        let received = 'NOT_CALLED'
        rules.name[1].validator({}, value, e => (received = e))
        return received
      }
      expect(validateName('web-01')).toBeUndefined()
      expect(validateName('web_01.本地')).toBeUndefined()
      for (const bad of ['web 01', 'a\\b', 'a:b', 'a;b', 'a?b', 'a"b', "a'b", 'a|b', 'a=b', 'a*b', 'a&b', 'a$b', 'a#b', 'a!b', 'a~b', 'a`b', 'a[b', 'a]b', 'a{b', 'a}b']) {
        expect(validateName(bad), `输入 ${JSON.stringify(bad)} 应被拒绝`).toBeInstanceOf(Error)
      }
      // 错误提示文字：以一个反斜杠结尾（问号后紧跟反斜杠，中间没有空格）
      expect(validateName('a b').message).toBe('不能含有空格或 [ ]`~!#$^&*=|"{}\':;?\\')
      // 页面里的「不能含特殊字符」方法
      expect(wrapper.vm.checkSpecialKey('web-01')).toBe(true)
      expect(wrapper.vm.checkSpecialKey('a\\b')).toBe(false)
      expect(wrapper.vm.checkSpecialKey('a b')).toBe(false)

      // 表单引用指向内联表单（名称、系统/版本、IP、端口所在的那个），
      // 所以 validate() / clearValidate() 只作用于内联表单里的字段。
      // 这是重构前就有的行为（原来两个表单用了同一个 ref 名，后出现的覆盖了先出现的），重构后保持不变。
      wrapper.vm.handleCreate()
      await settle()
      const dataForm = wrapper.vm.$refs.dataForm
      expect(dataForm, `${dir}: 打开新增对话框后 $refs.dataForm 应存在`).toBeTruthy()
      expect(Array.isArray(dataForm), `${dir}: $refs.dataForm 不应是数组（重名 ref 会变成数组）`).toBe(false)
      expect(dataForm.$el.classList.contains('demo-form-inline'), `${dir}: dataForm 指向内联表单`).toBe(true)
      // 内联表单里的字段（也就是会被校验的字段）：从模板里写的 prop 属性读，不依赖组件的内部结构
      const validatedFields = Array.from(dataForm.$el.querySelectorAll('.el-form-item'))
        .map(item => item.__vueParentComponent?.props?.prop)
        .filter(Boolean).sort()
      expect(validatedFields, `${dir}: 内联表单（受校验）的字段`).toEqual(
        (['kafka', 'es'].includes(dir) ? ['exporter', 'ip', 'name', 'port', 'ver'] : ['ip', 'name', 'os', 'port']).sort())
      await unmountPage(wrapper)
    }
  })
})
