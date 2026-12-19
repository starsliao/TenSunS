/**
 * 请求封装的测试：接口的查询参数必须按后端约定序列化。
 *
 * 其它测试都把 @/api/* 整个 mock 掉，请求实际发成什么样从来没被验证过。
 * axios 从 0.x 升到 1.x 后，params 里的对象默认会被拆成 query_dict[vendor]=… 的形式，
 * 而后端是 parser.add_argument('query_dict', type=str) 再 json.loads(...)，只认 JSON 字符串。
 * 这个测试不 mock api 模块和 axios，只把 axios 最底层的 adapter 换成记录器，
 * 然后按后端的方式去解析它要发出的 URL。
 */
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

// 整个文件共用一个 pinia：request-ops 顶层的 $store 代理在首次导入时就绑定了当时的 pinia，
// 每个用例各建一个会让代理读到旧实例。生产环境只有一个 pinia，这里保持一致。
setActivePinia(createPinia())
const request = (await import('@/utils/request-ops')).default

// 记录 axios 序列化后的完整 URL（在项目自己的拦截器之后执行，不改动项目的拦截器）
request.interceptors.request.use(config => {
  config.__serialized = request.getUri(config)
  return config
})

// 只拦截最底层：记录 axios 最终要发出的请求，不真正发出去
const sent = []
let lastHeaders
beforeEach(() => {
  sent.length = 0
  lastHeaders = undefined
  request.defaults.adapter = async config => {
    sent.push({ url: config.url, method: config.method, params: config.params, serialized: config.__serialized })
    lastHeaders = config.headers
    return { data: { code: 20000, data: 'ok' }, status: 200, statusText: 'OK', headers: {}, config }
  }
})
afterEach(() => {
  vi.restoreAllMocks()
})

// 与后端一致：从查询串里取某个参数，当作 JSON 字符串解析
const backendJsonArg = (url, name) => {
  const qs = new URL(url, 'http://x').searchParams
  if (!qs.has(name)) return undefined
  return JSON.parse(qs.get(name))
}
// 与后端 reqparse(type=str) 一致：查询串里没有这个键时得到 None
const backendStrArg = (url, name) => {
  const qs = new URL(url, 'http://x').searchParams
  return qs.has(name) ? qs.get(name) : null
}

describe('GET 请求的查询参数', () => {
  it('params 里的对象序列化成 JSON 字符串，后端能 json.loads', async () => {
    const api = await import('@/api/node-exporter')
    const query = { vendor: '腾讯云', account: '主账号', itype: 'ecs' }
    await api.getAllJobs(query)

    expect(sent).toHaveLength(1)
    expect(sent[0].method).toBe('get')
    // 不能出现 query_dict[vendor]= 这种被拆开的键
    expect(sent[0].serialized).not.toContain('query_dict%5B')
    expect(backendJsonArg(sent[0].serialized, 'query_dict')).toEqual(query)
  })

  it('对象的值为空字符串时同样能被后端解析（页面初始加载就是这种情况）', async () => {
    const api = await import('@/api/node-exporter')
    const query = { vendor: '', account: '', itype: '' }
    await api.getAllJobs(query)
    expect(backendJsonArg(sent[0].serialized, 'query_dict')).toEqual({ vendor: '', account: '', itype: '' })
  })

  it('exp 与 jms 的列表接口使用同一种约定', async () => {
    const exp = await import('@/api/exp')
    const jms = await import('@/api/jms')
    const query = { vendor: '', account: '' }
    await exp.getExpList(query)
    await jms.getJmsList(query)
    expect(backendJsonArg(sent[0].serialized, 'query_dict')).toEqual(query)
    expect(backendJsonArg(sent[1].serialized, 'query_dict')).toEqual(query)
  })

  it('字符串参数原样传递，特殊字符被正确编码', async () => {
    const api = await import('@/api/consul')
    await api.getInstances('web api/prod')
    // 空格可能被编码成 %20 或 +，两者后端解码结果相同；这里断言解码后的值
    expect(backendStrArg(sent[0].serialized, 'service_name')).toBe('web api/prod')
    expect(sent[0].serialized).toContain('service_name=web')
    expect(sent[0].serialized).toContain('%2Fprod')
  })

  it('值为 null / undefined 的参数不出现在查询串里（与后端缺省为 None 一致）', async () => {
    const api = await import('@/api/node-exporter')
    await api.getGroup('job-1')
    expect(sent[0].serialized).toContain('job_id=job-1')
    expect(sent[0].serialized).not.toContain('undefined')
    expect(sent[0].serialized).not.toContain('null')
  })

  it('每个 api 模块发出的请求都带可被后端解析的参数（逐个模块、逐个 GET 接口实际调用）', async () => {
    // 用能让后端走到 json.loads 的入参调用每个接口，只要有一个接口的查询串不是后端约定的形式，
    // 这里的 backendJsonArg / backendStrArg 就会得到 undefined 或 null
    const cases = {
      '@/api/exp': [{ fn: 'getExpList', args: [{ vendor: '', account: '' }], key: 'query_dict', json: true }],
      '@/api/jms': [{ fn: 'getJmsList', args: [{ vendor: '', account: '' }], key: 'query_dict', json: true }],
      '@/api/node-exporter': [
        { fn: 'getAllJobs', args: [{ vendor: '', account: '', itype: '' }], key: 'query_dict', json: true },
        { fn: 'getGroup', args: ['j1'], key: 'job_id' },
        { fn: 'getResList', args: ['j1'], key: 'job_id' },
        { fn: 'getCstEcsConfig', args: ['i1'], key: 'iid' }
      ],
      '@/api/rds': [{ fn: 'getJobRds', args: [], skip: true }, { fn: 'getCstRdsConfig', args: ['i1'], key: 'iid' }],
      '@/api/redis': [{ fn: 'getCstRedisConfig', args: ['i1'], key: 'iid' }],
      '@/api/kafka': [{ fn: 'getCstKafkaConfig', args: ['i1'], key: 'iid' }],
      '@/api/es': [{ fn: 'getCstEsConfig', args: ['i1'], key: 'iid' }],
      '@/api/consul': [{ fn: 'getInstances', args: ['svc 1'], key: 'service_name' }],
      '@/api/edit': [{ fn: 'findGroup', args: ['腾讯云', '主账号', 'ap-guangzhou'], key: 'region' }]
    }
    for (const [path, list] of Object.entries(cases)) {
      const mod = await import(path)
      for (const c of list) {
        if (c.skip) continue
        sent.length = 0
        await mod[c.fn](...c.args)
        expect(sent, `${path} ${c.fn} 没有发出请求`).toHaveLength(1)
        const got = c.json ? backendJsonArg(sent[0].serialized, c.key) : backendStrArg(sent[0].serialized, c.key)
        const want = c.args[c.args.length - 1]
        expect(got, `${path} ${c.fn} 的 ${c.key}`).toEqual(want)
      }
    }
  })
})

describe('其它请求细节', () => {
  it('携带登录 token（Authorization 头）', async () => {
    // token 存在 cookie 里：store 的 getters.token 为真时才加头，头的值也取自 cookie
    const { setToken } = await import('@/utils/auth')
    setToken('Bearer abc')
    const { useUserStore } = await import('@/store/modules/user')
    useUserStore().token = 'Bearer abc'
    const api = await import('@/api/node-exporter')
    await api.getRules()
    expect(lastHeaders.Authorization).toBe('Bearer abc')
  })

  it('没有登录时不带 Authorization 头', async () => {
    const { removeToken } = await import('@/utils/auth')
    removeToken()
    const { useUserStore } = await import('@/store/modules/user')
    useUserStore().token = ''
    const api = await import('@/api/node-exporter')
    await api.getRules()
    expect(lastHeaders.Authorization).toBeUndefined()
  })

  it('后端返回非 20000 时拒绝 Promise', async () => {
    const api = await import('@/api/node-exporter')
    request.defaults.adapter = async config => ({ data: { code: 50000, data: '出错了' }, status: 200, statusText: 'OK', headers: {}, config })
    await expect(api.getRules()).rejects.toThrow()
  })
})
