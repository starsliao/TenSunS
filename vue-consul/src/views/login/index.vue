<template>
  <div class="login-container" :style="{ 'background-image': 'url(' + loginbgimg + ')' }">
    <div v-if="isbig" class="title-container" style="text-align:center; padding: 160px 70px 0;">
      <br><br>
      <img :src="loginlogo" width="720" :height=height>
      <br><br>
    </div>
    <div v-else class="title-container" style="text-align:center; padding: 260px 70px 0;">
      <img :src="loginlogo" width="100" height="100"><br><br><br>
      <h1 style="font-size:40px" class="title">{{ logintitle }}</h1>
    </div>
    <!--
      图标放在 el-input 的 prefix / suffix 插槽里，由组件排在输入框内部。
      原来是把图标和输入框写成两个并排的 inline-block；Element Plus 的表单项是 flex 布局，
      这种写法会让图标被挤出输入框。
    -->
    <el-form ref="loginForm" :model="loginForm" :rules="loginRules" class="login-form" auto-complete="on" label-position="left" style="padding: 10px 100px 0;">
      <el-form-item prop="username">
        <el-input
          v-model="loginForm.username"
          placeholder="用户名"
          name="username"
          type="text"
          tabindex="1"
          auto-complete="on"
        >
          <template #prefix>
            <span class="input-icon">
              <svg-icon icon-class="user" />
            </span>
          </template>
        </el-input>
      </el-form-item>

      <el-form-item prop="password">
        <el-input
          :key="passwordType"
          ref="password"
          v-model="loginForm.password"
          :type="passwordType"
          placeholder="密码"
          name="password"
          tabindex="2"
          auto-complete="on"
          @keyup.enter="handleLogin"
        >
          <template #prefix>
            <span class="input-icon">
              <svg-icon icon-class="password" />
            </span>
          </template>
          <template #suffix>
            <span class="show-pwd" title="显示 / 隐藏密码" @click="showPwd">
              <svg-icon :icon-class="passwordType === 'password' ? 'eye' : 'eye-open'" />
            </span>
          </template>
        </el-input>
      </el-form-item>
      <!-- <el-checkbox v-model="loginForm.Ldapchecked" label="启动ldap验证" border class="ldap" /> -->
      <el-button :loading="loading" type="primary" round class="login-button" @click.prevent="handleLogin">登 录</el-button>
    </el-form>
    <div align="center" class="title-container">
      <span style="font-size:12px" class="title">{{ VER }}</span>
    </div>
    <div class="footer">
      <!-- 原来用的是 <center> 标签：它已被 HTML 废弃，Vue 3 还会把它当成组件去解析（控制台报警告）。改为用样式居中 -->
      <p class="footer-link"><el-link href="https://StarsL.cn" underline="never" target="_blank">Powered by StarsL.cn</el-link></p>
    </div>
  </div>
</template>

<script>
import { logo, getbgimg, getitle } from '@/api/login'
import smallogo from '@/assets/login_images/SLH.png'
import biglogo from '@/assets/login_images/tensuns.png'
import bgimg from '@/assets/login_images/bg.png'

export default {
  name: 'Login',
  data() {
    const validateUsername = (rule, value, callback) => {
      if (!value) {
        callback(new Error('Please enter the correct user name'))
      } else {
        callback()
      }
    }
    const validatePassword = (rule, value, callback) => {
      if (value.length < 6) {
        callback(new Error('The password can not be less than 6 digits'))
      } else {
        callback()
      }
    }
    return {
      loginForm: {
        username: 'admin',
        password: '',
        Ldapchecked: false // ldap验证开关
      },
      loginRules: {
        username: [{ required: true, trigger: 'blur', validator: validateUsername }],
        password: [{ required: true, trigger: 'blur', validator: validatePassword }]
      },
      loading: false,
      passwordType: 'password',
      loginlogo: '',
      loginbgimg: '',
      logintitle: 'Welcome to TenSunS',
      isbig: true,
      height: '330',
      redirect: undefined
    }
  },
  watch: {
    $route: {
      handler: function(route) {
        this.redirect = route.query && route.query.redirect
      },
      immediate: true
    }
  },
  created() {
    this.fetchtitle()
    this.getlogo()
    this.getbg()
  },
  methods: {
    getlogo() {
      logo().then(response => {
        if (response.data === 'default') {
          if (response.isbig === true) {
            this.loginlogo = biglogo
            this.isbig = true
          } else {
            this.loginlogo = smallogo
            this.isbig = false
          }
        } else {
          if (response.data === 'data:image/png;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7') {
            this.height = response.logoheight
          }
          this.loginlogo = response.data
          this.isbig = response.isbig
        }
      })
    },

    fetchtitle() {
      getitle().then(response => {
        if (response.data !== 'default') {
          this.logintitle = response.data
        }
      })
    },

    getbg() {
      getbgimg().then(response => {
        if (response.data === 'default') {
          this.loginbgimg = bgimg
        } else {
          this.loginbgimg = response.data
        }
      })
    },

    showPwd() {
      if (this.passwordType === 'password') {
        this.passwordType = ''
      } else {
        this.passwordType = 'password'
      }
      this.$nextTick(() => {
        this.$refs.password.focus()
      })
    },
    handleLogin() {
      this.$refs.loginForm.validate(valid => {
        if (valid) {
          this.loading = true
          this.$store.dispatch('user/login', this.loginForm).then(() => {
            this.$router.push({ path: this.redirect || '/' })
            this.loading = false
          }).catch(() => {
            this.loading = false
          })
        } else {
          console.log('error submit!!')
          return false
        }
      })
    }
  }
}
</script>

<style lang="scss">
/* 修复input 背景不协调 和光标变色 */
/* Detail see https://github.com/PanJiaChen/vue-element-admin/pull/927 */

$bg:#283443;
$light_gray:#fff;
$cursor: #fff;
$dark_gray:#889aa4;

@supports (-webkit-mask: none) and (not (cater-color: $cursor)) {
  .login-container .el-input input {
    color: $cursor;
  }
}

/* 重置 Element Plus 的部分默认样式 */
.login-container {
  // 输入框透明，透出页面背景。
  // Element Plus 的 el-input 比原来多一层 .el-input__wrapper：白底和边框阴影都画在这一层上，
  // 只把里面的 input 设成透明是不够的。
  .el-input {
    // 保持 Element Plus 默认的 inline-flex：改成 block 时没有 suffix 图标的输入框会按内容收缩，
    // 两个输入框的宽度就不一致了
    display: inline-flex;
    height: 47px;
    width: 100%;

    .el-input__wrapper {
      background: transparent;
      // Element Plus 用 box-shadow 画边框；聚焦时它会加深，这里一并去掉
      box-shadow: none !important;
      padding: 1px 11px;
      height: 47px;
    }

    input {
      background: transparent;
      border: 0px;
      -webkit-appearance: none;
      border-radius: 0px;
      padding: 12px 5px 12px 15px;
      color: $light_gray;
      height: 47px;
      caret-color: $cursor;

      &:-webkit-autofill {
        box-shadow: 0 0 0px 1000px $bg inset !important;
        -webkit-text-fill-color: $cursor !important;
      }
    }

    input::placeholder {
      color: rgba(255, 255, 255, 0.75);
    }
  }

  // 输入框内的图标（用户 / 锁）：颜色与原设计一致
  .input-icon {
    display: inline-flex;
    align-items: center;
    color: $dark_gray;
    font-size: 16px;

    .svg-icon {
      width: 1em;
      height: 1em;
      fill: currentColor;
    }
  }

  .login-button {
    width:60%;
    display: block;
    margin: 0 auto;
    margin-bottom:15px;
    border: 0px solid rgba(255, 255, 255, 0);
    background: rgba(0, 0, 0, 0.2);
  }
  .el-form-item {
    border: 0px solid rgba(255, 255, 255, 0);
    background: rgba(0, 0, 0, 0.1);
    border-radius: 5px;
    color: #454545;
  }
  .el-form-item__content {
    line-height: 33px;
    position: relative;
    font-size: 14px
  }
  .el-form-item__error {
    color: #ffd0d0;
  }
}
</style>

<style lang="scss" scoped>
$bg:#2d3a4b;
$dark_gray:#889aa4;
$light_gray:#eee;

.ldap{
  margin-bottom: 9px;
}

.login-container {
  // min-height: 100%;
  // width: 100%;
  // background-color: $bg;
  // overflow: hidden;
  width: 100%;
  height: 100%;
  //background-image: url("../../assets/login_images/bg.png");
  background-size: cover;
  background-position: center;
  position: relative;

  .login-form {
    position: relative;
    width: 460px;
    max-width: 100%;
    padding: 160px 35px 0;
    margin: 0 auto;
    overflow: hidden;
  }

  .tips {
    font-size: 14px;
    color: #fff;
    margin-bottom: 10px;

    span {
      &:first-of-type {
        margin-right: 16px;
      }
    }
  }

  .title-container {
    position: relative;

    .title {
      font-size: 26px;
      color: $light_gray;
      margin: 0px auto 20px auto;
      text-align: center;
      font-weight: bold;
    }
  }

  .footer {
    p {
      position:absolute;
      bottom:0px;
      padding:0px;
      margin:0px;
    }
    .footer-link {
      width: 100%;
      text-align: center;
    }
  }
  // 显示 / 隐藏密码：在 el-input 的 suffix 插槽里，随输入框排版，不再绝对定位
  .show-pwd {
    display: inline-flex;
    align-items: center;
    height: 100%;
    font-size: 16px;
    color: $dark_gray;
    cursor: pointer;
    user-select: none;
    margin-left: 4px;

    &:hover {
      color: $light_gray;
    }

    .svg-icon {
      width: 1em;
      height: 1em;
      fill: currentColor;
    }
  }
}
</style>
