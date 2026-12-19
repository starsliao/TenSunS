import axios from 'axios'
import { ElMessageBox, ElMessage } from 'element-plus'
import { $store } from '@/store'
import { getToken } from '@/utils/auth'

// 查询参数的序列化：对象 / 数组一律转成 JSON 字符串，其余（字符串、数字）按 axios 默认方式编码。
//
// 后端的约定是 parser.add_argument('query_dict', type=str) 再 json.loads(...)，
// 也就是查询串里的对象是一个 JSON 字符串：?query_dict={"vendor":"","account":""}。
// axios 0.x 默认就是这样序列化的；1.x 改成了方括号形式（?query_dict[vendor]=&query_dict[account]=），
// 后端解析不出 query_dict（得到 None），/api/jobs、/api/exp/list、/api/jms/list 会返回 500。
// 这里统一恢复成原来的约定，api/*.js 里的各个接口不需要改。
//
// encodeValue 与 axios 默认的编码规则相同（见 axios 的 helpers/buildURL.js 里的 encode）：
// encodeURIComponent 之后把 : $ , 和空格还原成明文，空格写成 +。
// 这样字符串参数的请求与不设置序列化器时逐字节相同（已用各类特殊字符实测）。
// 注意不是 AxiosURLSearchParams.js 里的那个 encode：两者规则不同，生效的是 buildURL 的这个。

function encodeValue(str) {
  return encodeURIComponent(str)
    .replace(/%3A/gi, ':')
    .replace(/%24/g, '$')
    .replace(/%2C/gi, ',')
    .replace(/%20/g, '+')
}

function serializeParams(params) {
  if (!params) return ''
  const pairs = []
  Object.keys(params).forEach(key => {
    const value = params[key]
    // 与 axios 一致：null / undefined 的参数不出现在查询串里
    if (value === null || typeof value === 'undefined') return
    const text = typeof value === 'object' ? JSON.stringify(value) : String(value)
    pairs.push(`${encodeValue(key)}=${encodeValue(text)}`)
  })
  return pairs.join('&')
}

// create an axios instance
const service = axios.create({
  // withCredentials: true, // send cookies when cross-domain requests
  baseURL: '',
  // 非nginx调试，填写后端的信息。
  // baseURL: 'http://192.168.1.120:2026',
  timeout: 10000, // request timeout
  paramsSerializer: { serialize: serializeParams }
})

// request interceptor
service.interceptors.request.use(
  config => {
    // do something before request is sent

    if ($store().getters.token) {
      // let each request carry token
      // ['X-Token'] is a custom headers key
      // please modify it according to the actual situation
      config.headers['Authorization'] = getToken()
    }
    return config
  },
  error => {
    // do something with request error
    console.log(error) // for debug
    return Promise.reject(error)
  }
)

// response interceptor
service.interceptors.response.use(
  /**
   * If you want to get http information such as headers or status
   * Please return  response => response
  */

  /**
   * Determine the request status by custom code
   * Here is just an example
   * You can also judge the status by HTTP Status Code
   */
  response => {
    const res = response.data

    // if the custom code is not 20000, it is judged as an error.
    if (res.code !== 20000) {
      ElMessage({
        message: res.data || 'Error',
        type: 'error',
        duration: 5 * 1000
      })

      // 50008: Illegal token; 50012: Other clients logged in; 50014: Token expired;
      if (res.code === 50008 || res.code === 50012 || res.code === 50014) {
        // to re-login
        ElMessageBox.confirm('登录状态已失效，可以取消后留在当前页面，或重新登录', '确认登出', {
          confirmButtonText: '重新登录',
          cancelButtonText: '取消',
          type: 'warning'
        }).then(() => {
          $store().dispatch('user/resetToken').then(() => {
            location.reload()
          })
        })
      }
      return Promise.reject(new Error(res.message || 'Error'))
    } else {
      return res
    }
  },
  error => {
    console.log('err' + error) // for debug
    ElMessage({
      message: error.message,
      type: 'error',
      duration: 5 * 1000
    })
    return Promise.reject(error)
  }
)

export default service
