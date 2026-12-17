import { defineStore } from 'pinia'
import { login, logout, getInfo } from '@/api/user-ops'
import { getToken, setToken, removeToken } from '@/utils/auth'
import { resetRouter } from '@/router'

const getDefaultState = () => ({
  token: getToken(),
  name: '',
  avatar: ''
})

export const useUserStore = defineStore('user', {
  state: getDefaultState,

  actions: {
    // 用户登录
    login(userInfo) {
      const { username, password, Ldapchecked } = userInfo
      return login({ username: username.trim(), password, ldap: Ldapchecked })
        .then(response => {
          const { data } = response
          this.token = data.token
          setToken(data.token)
        })
    },

    // 获取用户信息
    getInfo() {
      return getInfo(this.token).then(response => {
        const { data } = response
        if (!data) {
          return Promise.reject('Verification failed, please Login again.')
        }
        const { name, avatar } = data
        this.name = name
        this.avatar = avatar
        return data
      })
    },

    // 退出登录
    logout() {
      return logout().then(() => {
        removeToken()
        resetRouter()
        this.$reset()
      })
    },

    // 清除 token
    resetToken() {
      removeToken()
      this.$reset()
      return Promise.resolve()
    }
  }
})
