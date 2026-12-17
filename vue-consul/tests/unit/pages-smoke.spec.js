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

vi.mock('@/api/avd', () => ({ getAvdList: universal, getAvdConfig: universal, postAvdJob: universal, postAvdRun: universal }))
vi.mock('@/api/blackbox', () => ({ getAllList: universal, getAllInfo: universal, addService: universal, updateService: universal, delService: universal, getRules: universal, getPconfig: universal, getBconfig: universal }))
vi.mock('@/api/consul', () => ({ getHosts: universal, getServices: universal, getServicesName: universal, getInstances: universal, delSid: universal, addSid: universal, updateSid: universal }))
vi.mock('@/api/edit', () => ({ getCloud: universal, findGroup: universal, PostEditJob: universal }))
vi.mock('@/api/es', () => ({ getResList: universal, getJobEs: universal, getEsServicesList: universal, getEsConfig: universal, getEsRules: universal, postCstEs: universal, getCstEsConfig: universal, getCstEsList: universal }))
vi.mock('@/api/exp', () => ({ getExpList: universal, getExpConfig: universal, postExpJob: universal, postExpIsnotify: universal }))
vi.mock('@/api/jms', () => ({ getJmsList: universal, getJmsConfig: universal, postJmsConfig: universal, postJmsSwitch: universal, postJmsSync: universal }))
vi.mock('@/api/kafka', () => ({ getResList: universal, getJobKafka: universal, getKafkaServicesList: universal, getKafkaConfig: universal, getKafkaRules: universal, postCstKafka: universal, getCstKafkaConfig: universal, getCstKafkaList: universal }))
vi.mock('@/api/ldap', () => ({ setldap: universal, getLdap: universal, delLdap: universal }))
vi.mock('@/api/lightserver', () => ({ getResList: universal, getJobLightserver: universal, getLightserverServicesList: universal, getLightserverConfig: universal, getLightserverRules: universal, postCstLightserver: universal, getCstLightserverConfig: universal, getCstLightserverList: universal }))
vi.mock('@/api/login', () => ({ logo: universal, postnologo: universal, rebig: universal, resmall: universal, rebgimg: universal, retitle: universal, getbgimg: universal, getitle: universal, postitle: universal }))
vi.mock('@/api/node-exporter', () => ({ getAllJobs: universal, PostJob: universal, DelJob: universal, getGroup: universal, getResList: universal, getJobEcs: universal, getServicesList: universal, getConfig: universal, getRules: universal, postCstEcs: universal, getCstEcsConfig: universal, getCstEcsList: universal }))
vi.mock('@/api/rds', () => ({ getResList: universal, getJobRds: universal, getRdsServicesList: universal, getRdsConfig: universal, getRdsRules: universal, postCstRds: universal, getCstRdsConfig: universal, getCstRdsList: universal }))
vi.mock('@/api/redis', () => ({ getResList: universal, getJobRedis: universal, getRedisServicesList: universal, getRedisConfig: universal, getRedisRules: universal, postCstRedis: universal, getCstRedisConfig: universal, getCstRedisList: universal }))
vi.mock('@/api/selfes', () => ({ getAllList: universal, getAllInfo: universal, addService: universal, updateService: universal, delService: universal }))
vi.mock('@/api/selfkafka', () => ({ getAllList: universal, getAllInfo: universal, addService: universal, updateService: universal, delService: universal }))
vi.mock('@/api/selfnode', () => ({ getAllList: universal, getAllInfo: universal, addService: universal, updateService: universal, delService: universal }))
vi.mock('@/api/selfrds', () => ({ getAllList: universal, getAllInfo: universal, addService: universal, updateService: universal, delService: universal }))
vi.mock('@/api/selfredis', () => ({ getAllList: universal, getAllInfo: universal, addService: universal, updateService: universal, delService: universal }))
vi.mock('@/api/user-ops', () => ({ login: universal, getInfo: universal, logout: universal }))
vi.mock('@/vendor/Export2Excel', () => ({ export_json_to_excel: () => {} }))
vi.mock('highlight.js', () => ({ default: { highlightElement: () => {} } }))

// 静态导入全部页面（带模板字符串的动态 import 在 vitest 里无法可靠解析 @ 别名）
import Page_404 from '@/views/404'
import Page_avd_index from '@/views/avd/index'
import Page_blackbox_bconfig from '@/views/blackbox/bconfig'
import Page_blackbox_grafana from '@/views/blackbox/grafana'
import Page_blackbox_index from '@/views/blackbox/index'
import Page_blackbox_pconfig from '@/views/blackbox/pconfig'
import Page_blackbox_rules from '@/views/blackbox/rules'
import Page_consul_hosts from '@/views/consul/hosts'
import Page_consul_instances from '@/views/consul/instances'
import Page_consul_services from '@/views/consul/services'
import Page_dashboard_index from '@/views/dashboard/index'
import Page_es_grafana from '@/views/es/grafana'
import Page_es_index from '@/views/es/index'
import Page_es_lists from '@/views/es/lists'
import Page_es_pconfig from '@/views/es/pconfig'
import Page_es_rules from '@/views/es/rules'
import Page_es_self from '@/views/es/self'
import Page_jms_index from '@/views/jms/index'
import Page_kafka_grafana from '@/views/kafka/grafana'
import Page_kafka_index from '@/views/kafka/index'
import Page_kafka_lists from '@/views/kafka/lists'
import Page_kafka_pconfig from '@/views/kafka/pconfig'
import Page_kafka_rules from '@/views/kafka/rules'
import Page_kafka_self from '@/views/kafka/self'
import Page_ldap_index from '@/views/ldap/index'
import Page_ldap_logo from '@/views/ldap/logo'
import Page_ldap_user from '@/views/ldap/user'
import Page_lightserver_grafana from '@/views/lightserver/grafana'
import Page_lightserver_index from '@/views/lightserver/index'
import Page_lightserver_lists from '@/views/lightserver/lists'
import Page_lightserver_pconfig from '@/views/lightserver/pconfig'
import Page_lightserver_rules from '@/views/lightserver/rules'
import Page_login_index from '@/views/login/index'
import Page_node_exporter_exp from '@/views/node-exporter/exp'
import Page_node_exporter_grafana from '@/views/node-exporter/grafana'
import Page_node_exporter_index from '@/views/node-exporter/index'
import Page_node_exporter_jobs from '@/views/node-exporter/jobs'
import Page_node_exporter_lists from '@/views/node-exporter/lists'
import Page_node_exporter_pconfig from '@/views/node-exporter/pconfig'
import Page_node_exporter_rules from '@/views/node-exporter/rules'
import Page_node_exporter_self from '@/views/node-exporter/self'
import Page_rds_grafana from '@/views/rds/grafana'
import Page_rds_index from '@/views/rds/index'
import Page_rds_lists from '@/views/rds/lists'
import Page_rds_pconfig from '@/views/rds/pconfig'
import Page_rds_rules from '@/views/rds/rules'
import Page_rds_self from '@/views/rds/self'
import Page_redis_grafana from '@/views/redis/grafana'
import Page_redis_index from '@/views/redis/index'
import Page_redis_lists from '@/views/redis/lists'
import Page_redis_pconfig from '@/views/redis/pconfig'
import Page_redis_rules from '@/views/redis/rules'
import Page_redis_self from '@/views/redis/self'

const PAGES = {
  '404': Page_404,
  'avd/index': Page_avd_index,
  'blackbox/bconfig': Page_blackbox_bconfig,
  'blackbox/grafana': Page_blackbox_grafana,
  'blackbox/index': Page_blackbox_index,
  'blackbox/pconfig': Page_blackbox_pconfig,
  'blackbox/rules': Page_blackbox_rules,
  'consul/hosts': Page_consul_hosts,
  'consul/instances': Page_consul_instances,
  'consul/services': Page_consul_services,
  'dashboard/index': Page_dashboard_index,
  'es/grafana': Page_es_grafana,
  'es/index': Page_es_index,
  'es/lists': Page_es_lists,
  'es/pconfig': Page_es_pconfig,
  'es/rules': Page_es_rules,
  'es/self': Page_es_self,
  'jms/index': Page_jms_index,
  'kafka/grafana': Page_kafka_grafana,
  'kafka/index': Page_kafka_index,
  'kafka/lists': Page_kafka_lists,
  'kafka/pconfig': Page_kafka_pconfig,
  'kafka/rules': Page_kafka_rules,
  'kafka/self': Page_kafka_self,
  'ldap/index': Page_ldap_index,
  'ldap/logo': Page_ldap_logo,
  'ldap/user': Page_ldap_user,
  'lightserver/grafana': Page_lightserver_grafana,
  'lightserver/index': Page_lightserver_index,
  'lightserver/lists': Page_lightserver_lists,
  'lightserver/pconfig': Page_lightserver_pconfig,
  'lightserver/rules': Page_lightserver_rules,
  'login/index': Page_login_index,
  'node-exporter/exp': Page_node_exporter_exp,
  'node-exporter/grafana': Page_node_exporter_grafana,
  'node-exporter/index': Page_node_exporter_index,
  'node-exporter/jobs': Page_node_exporter_jobs,
  'node-exporter/lists': Page_node_exporter_lists,
  'node-exporter/pconfig': Page_node_exporter_pconfig,
  'node-exporter/rules': Page_node_exporter_rules,
  'node-exporter/self': Page_node_exporter_self,
  'rds/grafana': Page_rds_grafana,
  'rds/index': Page_rds_index,
  'rds/lists': Page_rds_lists,
  'rds/pconfig': Page_rds_pconfig,
  'rds/rules': Page_rds_rules,
  'rds/self': Page_rds_self,
  'redis/grafana': Page_redis_grafana,
  'redis/index': Page_redis_index,
  'redis/lists': Page_redis_lists,
  'redis/pconfig': Page_redis_pconfig,
  'redis/rules': Page_redis_rules,
  'redis/self': Page_redis_self,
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
      'avd': () => import('@/api/avd'),
      'blackbox': () => import('@/api/blackbox'),
      'consul': () => import('@/api/consul'),
      'edit': () => import('@/api/edit'),
      'es': () => import('@/api/es'),
      'exp': () => import('@/api/exp'),
      'jms': () => import('@/api/jms'),
      'kafka': () => import('@/api/kafka'),
      'ldap': () => import('@/api/ldap'),
      'lightserver': () => import('@/api/lightserver'),
      'login': () => import('@/api/login'),
      'node-exporter': () => import('@/api/node-exporter'),
      'rds': () => import('@/api/rds'),
      'redis': () => import('@/api/redis'),
      'selfes': () => import('@/api/selfes'),
      'selfkafka': () => import('@/api/selfkafka'),
      'selfnode': () => import('@/api/selfnode'),
      'selfrds': () => import('@/api/selfrds'),
      'selfredis': () => import('@/api/selfredis'),
      'user-ops': () => import('@/api/user-ops')
    }
    for (const [name, load] of Object.entries(apiLoaders)) {
      const real = await load()
      const actual = Object.keys(real).filter(k => k !== 'default' && k !== '__esModule').sort()
      const apiStubs = {
      'avd': { getAvdList: 1, getAvdConfig: 1, postAvdJob: 1, postAvdRun: 1 },
      'blackbox': { getAllList: 1, getAllInfo: 1, addService: 1, updateService: 1, delService: 1, getRules: 1, getPconfig: 1, getBconfig: 1 },
      'consul': { getHosts: 1, getServices: 1, getServicesName: 1, getInstances: 1, delSid: 1, addSid: 1, updateSid: 1 },
      'edit': { getCloud: 1, findGroup: 1, PostEditJob: 1 },
      'es': { getResList: 1, getJobEs: 1, getEsServicesList: 1, getEsConfig: 1, getEsRules: 1, postCstEs: 1, getCstEsConfig: 1, getCstEsList: 1 },
      'exp': { getExpList: 1, getExpConfig: 1, postExpJob: 1, postExpIsnotify: 1 },
      'jms': { getJmsList: 1, getJmsConfig: 1, postJmsConfig: 1, postJmsSwitch: 1, postJmsSync: 1 },
      'kafka': { getResList: 1, getJobKafka: 1, getKafkaServicesList: 1, getKafkaConfig: 1, getKafkaRules: 1, postCstKafka: 1, getCstKafkaConfig: 1, getCstKafkaList: 1 },
      'ldap': { setldap: 1, getLdap: 1, delLdap: 1 },
      'lightserver': { getResList: 1, getJobLightserver: 1, getLightserverServicesList: 1, getLightserverConfig: 1, getLightserverRules: 1, postCstLightserver: 1, getCstLightserverConfig: 1, getCstLightserverList: 1 },
      'login': { logo: 1, postnologo: 1, rebig: 1, resmall: 1, rebgimg: 1, retitle: 1, getbgimg: 1, getitle: 1, postitle: 1 },
      'node-exporter': { getAllJobs: 1, PostJob: 1, DelJob: 1, getGroup: 1, getResList: 1, getJobEcs: 1, getServicesList: 1, getConfig: 1, getRules: 1, postCstEcs: 1, getCstEcsConfig: 1, getCstEcsList: 1 },
      'rds': { getResList: 1, getJobRds: 1, getRdsServicesList: 1, getRdsConfig: 1, getRdsRules: 1, postCstRds: 1, getCstRdsConfig: 1, getCstRdsList: 1 },
      'redis': { getResList: 1, getJobRedis: 1, getRedisServicesList: 1, getRedisConfig: 1, getRedisRules: 1, postCstRedis: 1, getCstRedisConfig: 1, getCstRedisList: 1 },
      'selfes': { getAllList: 1, getAllInfo: 1, addService: 1, updateService: 1, delService: 1 },
      'selfkafka': { getAllList: 1, getAllInfo: 1, addService: 1, updateService: 1, delService: 1 },
      'selfnode': { getAllList: 1, getAllInfo: 1, addService: 1, updateService: 1, delService: 1 },
      'selfrds': { getAllList: 1, getAllInfo: 1, addService: 1, updateService: 1, delService: 1 },
      'selfredis': { getAllList: 1, getAllInfo: 1, addService: 1, updateService: 1, delService: 1 },
      'user-ops': { login: 1, getInfo: 1, logout: 1 }
      }
      const stubbed = Object.keys(apiStubs[name] || {}).sort()
      if (JSON.stringify(actual) !== JSON.stringify(stubbed)) {
        drift.push(`${name}: 实际导出 [${actual}] 与桩 [${stubbed}] 不一致`)
      }
    }
    expect(drift).toEqual([])
  })
})
