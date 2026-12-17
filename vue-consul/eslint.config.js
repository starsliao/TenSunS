import js from '@eslint/js'
import pluginVue from 'eslint-plugin-vue'
import globals from 'globals'

// 代码检查配置（ESLint 的 flat config）。
//
// 这个配置的重点是发现真正的问题，而不是统一格式：
// - no-undef：引用了没有 import 的变量。打包器（Rolldown / Rollup / webpack）不做这项检查，
//   所以「data() 里用了图标名但忘了 import」这类问题构建能通过，页面打开却白屏。
//   tests/unit/pages-smoke.spec.js 也能发现这类问题，lint 的好处是不用跑起来就能发现。
// - 其余格式类的规则（缩进、引号、分号等）没有启用，避免淹没真正需要看的告警。

export default [
  {
    ignores: ['dist/**', 'node_modules/**', 'public/**', 'build/*.js', 'src/assets/**'],
  },
  js.configs.recommended,
  ...pluginVue.configs['flat/recommended'],
  {
    languageOptions: {
      ecmaVersion: 'latest',
      sourceType: 'module',
      globals: { ...globals.browser, ...globals.node },
    },
    rules: {
      /* ---- 错误类：保持开启或收紧 ---- */
      'no-undef': 'error',
      'no-unused-vars': ['error', { args: 'none', varsIgnorePattern: '^_' }],
      'no-dupe-keys': 'error',
      'no-unreachable': 'error',
      'eqeqeq': ['error', 'always', { null: 'ignore' }],
      // 历史代码里有大量 var；改成 let/const 是安全的，但属于风格调整，不作为错误
      'no-var': 'warn',
      'prefer-const': 'error',
      'vue/no-unused-components': 'error',
      'vue/no-unused-vars': 'error',
      'vue/no-dupe-keys': 'error',
      'vue/no-reserved-keys': 'error',
      'vue/require-v-for-key': 'error',
      'vue/no-use-v-if-with-v-for': 'error',
      'vue/no-mutating-props': 'error',
      'vue/no-setup-props-reactivity-loss': 'error',
      'vue/no-unused-refs': 'error',
      'vue/valid-template-root': 'error',
      'vue/no-parsing-error': 'error',
      'vue/no-async-in-computed-properties': 'error',
      'vue/no-side-effects-in-computed-properties': 'error',
      'vue/return-in-computed-property': 'error',
      'vue/no-reserved-component-names': 'error',

      /* ---- 格式类：不启用。它们不影响代码是否正确 ---- */
      'vue/max-attributes-per-line': 'off',
      'vue/singleline-html-element-content-newline': 'off',
      'vue/multiline-html-element-content-newline': 'off',
      'vue/html-self-closing': 'off',
      'vue/html-indent': 'off',
      'vue/html-closing-bracket-newline': 'off',
      'vue/name-property-casing': 'off',
      'vue/order-in-components': 'off',
      'vue/attributes-order': 'off',
      'vue/require-default-prop': 'off',
      'vue/require-prop-types': 'off',
      'vue/no-v-html': 'off',
      'vue/html-quotes': 'off',
      'vue/first-attribute-linebreak': 'off',
      'vue/html-block-trailing-newline': 'off',
      'vue/multi-word-component-names': 'off',   // 本项目很多页面组件就叫 index / self / lists，是有意的命名
      'no-irregular-whitespace': 'off',
      'no-console': 'off',
      'no-debugger': process.env.NODE_ENV === 'production' ? 'error' : 'off',
    },
  },
  {
    // 测试文件：vitest 的全局函数（describe / it 等）与允许的 any 形态的调用
    files: ['tests/**/*.js', 'vite.config.js'],
    languageOptions: {
      globals: { ...globals.node, describe: 'readonly', it: 'readonly', expect: 'readonly',
                 vi: 'readonly', beforeEach: 'readonly', afterEach: 'readonly', beforeAll: 'readonly',
                 afterAll: 'readonly', suite: 'readonly', test: 'readonly' },
    },
    rules: {
      'no-unused-vars': ['warn', { args: 'none', varsIgnorePattern: '^_' }],
    },
  },
]
