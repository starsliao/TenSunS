import { mapState as piniaMapState, mapActions as piniaMapActions, storeToRefs } from 'pinia'
import { useAppStore } from './modules/app'
import { useSettingsStore } from './modules/settings'
import { useUserStore } from './modules/user'

export { createPinia } from 'pinia'
export { useAppStore } from './modules/app'
export { useSettingsStore } from './modules/settings'
export { useUserStore } from './modules/user'

// Vuex 风格的命名空间与 pinia store 的对应关系：'app/toggleSideBar' -> useAppStore().toggleSideBar()
const STORES = { app: useAppStore, settings: useSettingsStore, user: useUserStore }

// 把 'app/toggleSideBar' 解析成对应的 store 实例与 action 名。
// 统一返回对象：找不到时返回 { error }，由调用方决定如何处理，避免返回类型不一致。
function resolve(type) {
  const [namespace, action] = String(type).split('/')
  const useStore = STORES[namespace]
  if (!useStore) {
    return { error: new Error(`未知的 store action: ${type}`) }
  }
  const store = useStore()
  if (typeof store[action] !== 'function') {
    return { error: new Error(`未知的 store action: ${type}`) }
  }
  return { store, action }
}

/**
 * $store 兼容层：迁移到 pinia 后，仍支持页面里 Vuex 风格的调用
 *   this.$store.state.app.sidebar / this.$store.getters.token / this.$store.dispatch('user/logout')
 * 新代码建议直接使用 useXxxStore()。
 */
function createStoreProxy() {
  const app = useAppStore()
  const settings = useSettingsStore()
  const user = useUserStore()
  return {
    get state() {
      return { app: app.$state, settings: settings.$state, user: user.$state }
    },
    get getters() {
      return {
        sidebar: app.sidebar,
        device: app.device,
        token: user.token,
        avatar: user.avatar,
        name: user.name
      }
    },
    // 与 Vuex 一致：dispatch 总是返回 Promise，未知的 action 返回被拒绝的 Promise
    dispatch(type, payload) {
      try {
        const { store, action, error } = resolve(type)
        if (error) return Promise.reject(error)
        return Promise.resolve(store[action](payload))
      } catch (e) {
        return Promise.reject(e)
      }
    },
    commit(type, payload) {
      // 迁移前的 Vuex mutation 已并入 pinia 的 action，commit 与 dispatch 等价
      return this.dispatch(type, payload)
    }
  }
}

export function $store() {
  return createStoreProxy()
}

// 兼容 Vuex 的 mapGetters：用法不变，内部改为 pinia 的 mapState
export function mapGetters(keys) {
  const mapped = {}
  for (const key of keys) {
    const useStore = key === 'sidebar' || key === 'device' ? useAppStore : useUserStore
    mapped[key] = function() {
      return useStore()[key]
    }
  }
  return mapped
}

// 兼容 Vuex 的 mapState：支持数组与对象（带命名空间）两种写法
export function mapState(...args) {
  if (args.length === 1) return piniaMapState(useAppStore, args[0])
  return piniaMapState(...args)
}

// 兼容 Vuex 的 mapActions：支持 ['a', 'b'] 与 { app: ['toggleSideBar'], user: ['logout'] } 两种写法
export function mapActions(...args) {
  const [first] = args
  if (args.length === 1 && !Array.isArray(first) && typeof first === 'object') {
    const mapped = {}
    for (const [namespace, actions] of Object.entries(first)) {
      const useStore = STORES[namespace]
      for (const key of [].concat(actions)) {
        mapped[key] = function(payload) {
          return useStore()[key](payload)
        }
      }
    }
    return mapped
  }
  return piniaMapActions(...args)
}

export { storeToRefs }

// 默认导出：兼容 `import store from '@/store'` 的旧写法（每次访问都取最新的 pinia 状态）
export default {
  get state() {
    return $store().state
  },
  get getters() {
    return $store().getters
  },
  dispatch(type, payload) {
    return $store().dispatch(type, payload)
  },
  commit(type, payload) {
    return $store().dispatch(type, payload)
  }
}
