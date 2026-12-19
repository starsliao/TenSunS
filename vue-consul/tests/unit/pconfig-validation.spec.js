/**
 * Prometheus 配置页（各资源的 pconfig）的必填校验。
 *
 * 这些页面的配置是按所选的服务（以及系统类型）生成的，什么都不选直接点「生成配置」，
 * 后端会返回空配置，页面上原来的说明文字被清空，用户不知道哪里错了。
 * 这里验证：没选必填项时给出提示、不发请求、页面不进入加载状态；选了之后正常请求。
 */
import { describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import ElementPlus from 'element-plus'

// vi.mock 会被提升到文件顶部，它用到的变量必须放在 vi.hoisted 里
const { calls, ok } = vi.hoisted(() => {
  const calls = []
  const ok = () => {
    calls.push('request')
    return Promise.resolve({ code: 20000, configs: '  - job_name: generated' })
  }
  return { calls, ok }
})
vi.mock('@/api/node-exporter', () => ({
  getServicesList: () => Promise.resolve({ services_list: ['cloud_prod_ecs'] }),
  getConfig: ok, getRules: () => Promise.resolve({ rules: '' }), getAllJobs: () => Promise.resolve({ all_jobs: [] }),
  getJobEcs: () => Promise.resolve({}), getResList: () => Promise.resolve({ res_list: [] }), getGroup: () => Promise.resolve({}),
  getCstEcsConfig: () => Promise.resolve({}), getCstEcsList: () => Promise.resolve({}), postCstEcs: ok, PostJob: ok, DelJob: ok
}))
vi.mock('@/api/lightserver', () => ({
  getLightserverServicesList: () => Promise.resolve({ services_list: ['cloud_prod_lightserver'] }),
  getLightserverConfig: ok, getLightserverRules: () => Promise.resolve({ rules: '' }), getJobLightserver: () => Promise.resolve({}),
  getResList: () => Promise.resolve({ res_list: [] }), getLightserverConfig2: ok,
  postCstLightserver: ok, getCstLightserverConfig: () => Promise.resolve({}), getCstLightserverList: () => Promise.resolve({})
}))
vi.mock('@/api/rds', () => ({
  getRdsServicesList: () => Promise.resolve({ services_list: ['cloud_prod_rds'] }), getJobRds: () => Promise.resolve({ jobrds: ['cloud/prod/rds/cn'] }),
  getRdsConfig: ok, getRdsRules: () => Promise.resolve({ rules: '' }), getResList: () => Promise.resolve({ res_list: [] }),
  postCstRds: ok, getCstRdsConfig: () => Promise.resolve({}), getCstRdsList: () => Promise.resolve({})
}))
vi.mock('@/api/redis', () => ({
  getRedisServicesList: () => Promise.resolve({ services_list: ['cloud_prod_redis'] }), getJobRedis: () => Promise.resolve({ jobredis: ['cloud/prod/redis/cn'] }),
  getRedisConfig: ok, getRedisRules: () => Promise.resolve({ rules: '' }), getResList: () => Promise.resolve({ res_list: [] }),
  postCstRedis: ok, getCstRedisConfig: () => Promise.resolve({}), getCstRedisList: () => Promise.resolve({})
}))
vi.mock('@/api/kafka', () => ({
  getKafkaServicesList: () => Promise.resolve({ services_list: ['cloud_prod_kafka'] }), getJobKafka: () => Promise.resolve({}),
  getKafkaConfig: ok, getKafkaRules: () => Promise.resolve({ rules: '' }), getResList: () => Promise.resolve({ res_list: [] }),
  postCstKafka: ok, getCstKafkaConfig: () => Promise.resolve({}), getCstKafkaList: () => Promise.resolve({})
}))
vi.mock('@/api/es', () => ({
  getEsServicesList: () => Promise.resolve({ services_list: ['cloud_prod_es'] }), getJobEs: () => Promise.resolve({}),
  getEsConfig: ok, getEsRules: () => Promise.resolve({ rules: '' }), getResList: () => Promise.resolve({ res_list: [] }),
  postCstEs: ok, getCstEsConfig: () => Promise.resolve({}), getCstEsList: () => Promise.resolve({})
}))
vi.mock('highlight.js', () => ({ default: { highlightElement: () => {} } }))

import EcsPconfig from '@/views/node-exporter/pconfig'
import LightserverPconfig from '@/views/lightserver/pconfig'
import RdsPconfig from '@/views/rds/pconfig'
import RedisPconfig from '@/views/redis/pconfig'
import KafkaPconfig from '@/views/kafka/pconfig'
import EsPconfig from '@/views/es/pconfig'

const PAGES = [
  ['ECS', EcsPconfig, 'fetchEcsConfig', true],
  ['轻量服务器', LightserverPconfig, 'fetchLightserverConfig', true],
  ['MySQL', RdsPconfig, 'fetchRdsConfig', false],
  ['REDIS', RedisPconfig, 'fetchRedisConfig', false],
  ['KAFKA', KafkaPconfig, 'fetchKafkaConfig', false],
  ['ES', EsPconfig, 'fetchEsConfig', false]
]

async function mountPage(Component) {
  setActivePinia(createPinia())
  const warnings = []
  const wrapper = mount(Component, {
    global: {
      plugins: [ElementPlus],
      // 页面用到的两个自定义指令在 jsdom 里不需要真正工作（剪贴板、代码高亮）
      directives: {
        clipboard: {},
        highlightjs: {}
      },
      mocks: { $message: { warning: m => warnings.push(m), error: m => warnings.push(m), success: m => warnings.push(m) } }
    }
  })
  // 等页面初始化（拉取服务下拉选项）
  await new Promise(resolve => setTimeout(resolve, 0))
  await wrapper.vm.$nextTick()
  return { wrapper, warnings }
}

describe.each(PAGES)('%s 的 Prometheus 配置页', (name, Component, method, needOs) => {
  it('什么都不选就点生成：给出提示、不发请求、页面原来的说明不被清空', async () => {
    calls.length = 0
    const { wrapper, warnings } = await mountPage(Component)
    const before = wrapper.vm.configs
    wrapper.vm[method]()
    await wrapper.vm.$nextTick()
    expect(calls, '不应发出请求').toHaveLength(0)
    expect(warnings).toContain('请先选择需要生成配置的服务')
    expect(wrapper.vm.configs, '页面上的说明文字不应被清空').toBe(before)
    expect(wrapper.vm.listLoading, '校验没通过时不应进入加载状态').toBe(false)
    wrapper.unmount()
  })

  if (needOs) {
    it('只选了服务、没选系统类型：提示选择系统类型，不发请求', async () => {
      calls.length = 0
      const { wrapper, warnings } = await mountPage(Component)
      wrapper.vm.services = ['cloud_prod_ecs']
      wrapper.vm[method]()
      await wrapper.vm.$nextTick()
      expect(calls).toHaveLength(0)
      expect(warnings).toContain('请先选择系统类型（linux / windows）')
      expect(wrapper.vm.listLoading).toBe(false)
      wrapper.unmount()
    })
  }

  it('必填项都选了：发出请求并显示生成的配置', async () => {
    calls.length = 0
    const { wrapper, warnings } = await mountPage(Component)
    wrapper.vm.services = ['cloud_prod_ecs']
    if (needOs) wrapper.vm.ostype = ['linux']
    wrapper.vm[method]()
    // 请求是异步的：发出后 listLoading 为 true，返回后变回 false
    expect(wrapper.vm.listLoading, '请求期间处于加载状态').toBe(true)
    await new Promise(resolve => setTimeout(resolve, 0))
    await wrapper.vm.$nextTick()
    expect(calls).toHaveLength(1)
    expect(warnings).toEqual([])
    expect(wrapper.vm.configs).toContain('job_name: generated')
    expect(wrapper.vm.listLoading).toBe(false)
    wrapper.unmount()
  })
})
