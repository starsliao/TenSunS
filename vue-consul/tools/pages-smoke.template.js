import { describe, it, expect, vi } from 'vitest'
import { mount, config } from '@vue/test-utils'
import { createPinia } from 'pinia'
import ElementPlus from 'element-plus'

// 这个测试的目的：让路由里的每一个页面都真正「运行」一次。
//
// 构建通过并不代表页面能打开——打包器不检查未定义的标识符。像 data() 里引用了一个
// 没有 import 的图标名，构建照常通过，页面打开却是白屏。这里把每个页面挂载一遍，
// data() / created() / mounted() 都会真实执行，这类问题会直接暴露出来。
//
// 所有接口模块统一打桩：不发送任何请求，返回能让页面完成初始化的数据。
//
// 本文件由 tools/gen-pages-smoke.py 生成，不要手工编辑。
// 新增页面或 api 函数后重新运行它即可。

const { universal } = vi.hoisted(() => {
  // 字段名取自各页面实际读取的 response.xxx（「xxx_list」与「xxx」两种命名都有，按页面实际使用的写）
  const universal = () => Promise.resolve({
    code: 20000, data: 'ok', message: 'ok',
    // 下拉选项
    vendor_list: [], account_list: [], region_list: [], group_list: [], services_list: [], ostype_list: [],
    itype_list: [], services_name: [], module_list: [], company_list: [], project_list: [], env_list: [],
    // 各类资源列表 / 任务列表
    all_list: [], res_list: [], all_jobs: [], ecs_list: [], avd_list: [], exp_list: [], amount_list: [],
    jms_list: [], instances: [], services: [], entlist: [], group: [],
    jobecs: [], jobrds: [], jobredis: [], jobes: [], jobkafka: [], joblightserver: [],
    // 配置文本
    configs: '', rules: '', pconfig: '', bconfig: '',
    // 结构化配置
    cloud_dict: {}, services_dict: {}, jms_config: {}, jms_sync: {}, avd_config: {}, exp_config: {},
    cst_ecs: {}, cst_rds: {}, cst_redis: {}, cst_es: {}, cst_kafka: {}, cst_lightserver: {},
    // LDAP 配置：页面模板在数据返回前就会读取 ruleForm.ldap_url 等字段，所以要给全
    ldap_info: { ldap_url: '127.0.0.1', port: '389', rule: '', password: '', ldapusr: '', allow: '' },
    // 登录页
    logo: 'default', title: 'default', bgimg: 'default', isbig: false, logoheight: '450',
    // Consul 主机信息
    host: {}, cpu: {}, memory: {}, disk: {}, pmem: 0, pdisk: 0
  })
  return { universal }
})

/*__API_MOCKS__*/
vi.mock('@/vendor/Export2Excel', () => ({ export_json_to_excel: () => {} }))
vi.mock('highlight.js', () => ({ default: { highlightElement: () => {} } }))

// 静态导入全部页面（带模板字符串的动态 import 在 vitest 里无法可靠解析 @ 别名）
/*__PAGE_IMPORTS__*/

const PAGES = {
/*__PAGE_TABLE__*/
}

config.global.plugins = [ElementPlus, createPinia()]
config.global.mocks = {
  $store: { getters: { token: 'test-token', name: 'admin' },
            state: { app: { sidebar: { opened: true, withoutAnimation: false }, device: 'desktop' },
                     settings: { sidebarLogo: true, fixedHeader: false } },
            dispatch: () => Promise.resolve() },
  $route: { path: '/', fullPath: '/', query: {}, params: {}, meta: {}, matched: [], name: '' },
  $router: { push: () => {}, replace: () => {}, options: { routes: [] } }
}
// 只替换会发起网络请求的组件；表格、表单、对话框用真实的 Element Plus 组件
config.global.stubs = {
  ElUpload: { props: ['action'], template: '<div class="el-upload" />' },
  Pagination: true,
  transition: false,
  'transition-group': false
}

// jsdom 没有布局能力，label-width="auto" 会得到 NaN 并输出错误，与被测逻辑无关，静音。
// （不要伪造测量结果：Element Plus 会反复测量直到宽度稳定，伪造的值可能让它一直循环。）
vi.spyOn(console, 'error').mockImplementation((...args) => {
  const message = String(args[0]?.message ?? args[0] ?? '')
  if (message.includes('unexpected width')) return
  console.warn('[console.error]', ...args)
})
vi.setConfig({ testTimeout: 120000 })

const tick = (ms = 0) => new Promise(resolve => setTimeout(resolve, ms))

describe('所有页面都能正常打开（冒烟测试）', () => {
  it('路由里的每个页面挂载后，data() / created() / mounted() 都不抛异常', async() => {
    const failures = []
    for (const [name, Component] of Object.entries(PAGES)) {
      let wrapper
      try {
        wrapper = mount(Component, { attachTo: document.body })
        // 等待 created() 里发起的请求返回并完成渲染
        await tick(40)
        await wrapper.vm.$nextTick()
        expect(wrapper.element.nodeType).toBe(1)
      } catch (e) {
        failures.push(`${name}: ${e && e.message ? e.message.split('\n')[0] : e}`)
      } finally {
        if (wrapper) {
          // 卸载前把还没执行的异步回调（$nextTick、接口返回）处理完：
          // 页面会在这些回调里访问 this.$refs.xxx，卸载后再执行就是 undefined
          await tick(20)
          try { wrapper.unmount() } catch (e) { failures.push(`${name} (卸载时): ${e && e.message}`) }
        }
      }
      document.body.innerHTML = ''
    }
    expect(failures, '以下页面挂载失败：\n' + failures.join('\n')).toEqual([])
  })

  it('桩覆盖了每个 api 模块的全部导出函数（不一致时重新运行 tools/gen-pages-smoke.py）', async() => {
    const drift = []
    const apiLoaders = {
/*__API_LOADERS__*/
    }
    for (const [name, load] of Object.entries(apiLoaders)) {
      const real = await load()
      const actual = Object.keys(real).filter(k => k !== 'default' && k !== '__esModule').sort()
      const apiStubs = {
/*__API_STUBS__*/
      }
      const stubbed = Object.keys(apiStubs[name] || {}).sort()
      if (JSON.stringify(actual) !== JSON.stringify(stubbed)) {
        drift.push(`${name}: 实际导出 [${actual}] 与桩 [${stubbed}] 不一致`)
      }
    }
    expect(drift).toEqual([])
  })
})
