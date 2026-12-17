import { describe, it, expect, beforeEach, vi } from 'vitest'
import { setActivePinia, createPinia } from 'pinia'
import Cookies from 'js-cookie'

// user store 依赖的 api 与 router 模块会在导入时牵出整套应用，这里打桩隔离
vi.mock('@/api/user-ops', () => ({
  login: vi.fn(),
  logout: vi.fn(),
  getInfo: vi.fn()
}))
vi.mock('@/router', () => ({ resetRouter: vi.fn() }))

// 在导入 store 之前先激活一个 pinia：store 模块在求值时不会创建实例，但 useXxxStore() 需要有活动的 pinia
setActivePinia(createPinia())
import storeDefault, { useAppStore, useSettingsStore, useUserStore, mapGetters, mapActions, $store } from '@/store'
import { login as apiLogin, logout as apiLogout, getInfo as apiGetInfo } from '@/api/user-ops'
import { resetRouter } from '@/router'

beforeEach(() => {
  setActivePinia(createPinia())
  Cookies.remove('vue_admin_template_token')
  Cookies.remove('sidebarStatus')
})

describe('app store', () => {
  it('默认展开侧边栏，切换后收起并写入 cookie', () => {
    const app = useAppStore()
    expect(app.sidebar.opened).toBe(true)
    app.toggleSideBar()
    expect(app.sidebar.opened).toBe(false)
    expect(Cookies.get('sidebarStatus')).toBe('0')
    app.toggleSideBar()
    expect(app.sidebar.opened).toBe(true)
    expect(Cookies.get('sidebarStatus')).toBe('1')
  })

  it('closeSideBar 收起侧边栏并记录是否禁用动画', () => {
    const app = useAppStore()
    app.closeSideBar({ withoutAnimation: true })
    expect(app.sidebar.opened).toBe(false)
    expect(app.sidebar.withoutAnimation).toBe(true)
  })

  it('toggleDevice 切换设备类型', () => {
    const app = useAppStore()
    expect(app.device).toBe('desktop')
    app.toggleDevice('mobile')
    expect(app.device).toBe('mobile')
  })
})

describe('settings store', () => {
  it('只允许修改已存在的配置项', () => {
    const settings = useSettingsStore()
    const before = { ...settings.$state }
    settings.changeSetting({ key: 'fixedHeader', value: true })
    expect(settings.fixedHeader).toBe(true)
    settings.changeSetting({ key: 'notExist', value: 1 })
    expect({ ...settings.$state }).toEqual({ ...before, fixedHeader: true })
    expect(settings.$state).not.toHaveProperty('notExist')
  })
})

describe('user store', () => {
  it('login 成功后保存 token', async() => {
    apiLogin.mockResolvedValue({ data: { token: 'tok-1' } })
    const user = useUserStore()
    await user.login({ username: ' admin ', password: 'p', Ldapchecked: false })
    expect(apiLogin).toHaveBeenCalledWith({ username: 'admin', password: 'p', ldap: false })
    expect(user.token).toBe('tok-1')
  })

  it('getInfo 保存用户名；返回空数据时拒绝', async() => {
    const user = useUserStore()
    user.token = 'tok'
    apiGetInfo.mockResolvedValue({ data: { name: 'admin', avatar: '/a.png' } })
    const data = await user.getInfo()
    expect(user.name).toBe('admin')
    expect(user.avatar).toBe('/a.png')
    expect(data.name).toBe('admin')
    apiGetInfo.mockResolvedValue({ data: null })
    await expect(user.getInfo()).rejects.toBeTruthy()
  })

  it('logout 清除 token 并重置状态', async() => {
    apiLogout.mockResolvedValue({})
    const user = useUserStore()
    user.token = 'tok'
    user.name = 'admin'
    await user.logout()
    expect(resetRouter).toHaveBeenCalled()
    expect(user.name).toBe('')
  })

  it('resetToken 清除状态并返回已解决的 Promise', async() => {
    const user = useUserStore()
    user.token = 'tok'
    user.name = 'admin'
    await expect(user.resetToken()).resolves.toBeUndefined()
    expect(user.name).toBe('')
  })
})

describe('$store 兼容层（Vuex 风格调用）', () => {
  it('state 与 getters 反映各 store 的当前值', () => {
    useAppStore().toggleDevice('mobile')
    const user = useUserStore()
    user.token = 'tok'
    user.name = 'admin'
    const store = $store()
    expect(store.state.app.device).toBe('mobile')
    expect(store.state.app.sidebar.opened).toBe(true)
    expect(store.state.settings).toHaveProperty('fixedHeader')
    expect(store.getters.sidebar.opened).toBe(true)
    expect(store.getters.device).toBe('mobile')
    expect(store.getters.token).toBe('tok')
    expect(store.getters.name).toBe('admin')
  })

  it('dispatch 按命名空间调用对应的 action', async() => {
    const store = $store()
    await store.dispatch('app/toggleSideBar')
    expect(store.state.app.sidebar.opened).toBe(false)
    await store.dispatch('app/toggleDevice', 'mobile')
    expect(store.state.app.device).toBe('mobile')
    await store.dispatch('user/resetToken')
    expect(store.getters.name).toBe('')
  })

  it('commit 与 dispatch 等价', async() => {
    const store = $store()
    await store.commit('app/toggleSideBar')
    expect(store.state.app.sidebar.opened).toBe(false)
  })

  it('未知的 action 返回被拒绝的 Promise', async() => {
    await expect($store().dispatch('nope/action')).rejects.toThrow(/未知的 store action/)
    await expect($store().dispatch('app/notExist')).rejects.toThrow(/未知的 store action/)
  })

  it('默认导出的 store 对象与 $store() 行为一致', async() => {
    await storeDefault.dispatch('app/toggleSideBar')
    expect(storeDefault.state.app.sidebar.opened).toBe(false)
    expect(storeDefault.getters.sidebar.opened).toBe(false)
  })

  it('mapGetters 把 getters 映射为计算属性', () => {
    useAppStore().toggleDevice('mobile')
    const mapped = mapGetters(['sidebar', 'device', 'token'])
    expect(Object.keys(mapped)).toEqual(['sidebar', 'device', 'token'])
    expect(mapped.sidebar()).toEqual({ opened: true, withoutAnimation: false })
    expect(mapped.device()).toBe('mobile')
    expect(mapped.token()).toBeUndefined()
  })

  it('mapActions 支持命名空间对象写法', () => {
    const mapped = mapActions({ app: ['toggleDevice'], user: ['resetToken'] })
    mapped.toggleDevice('mobile')
    expect(useAppStore().device).toBe('mobile')
    expect(typeof mapped.resetToken).toBe('function')
  })
})
