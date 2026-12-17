# Vue 3 + Element Plus 写法说明

本项目的前端已从 Vue 2 + Element UI 迁移到 **Vue 3 + Element Plus + Vite**。页面里的写法与网上常见的
vue-element-admin（Vue 2）教程有不少差别，这份说明记录了两者对照的写法，**新增或修改页面时请按右列（Vue 3）的写法**。

## 约定

- **不要改变接口行为**：接口路径、请求参数、字段名、校验规则都属于对外约定，调整时前后端要一起改。
- **Prometheus 服务发现的切换（Consul SD / HTTP SD）**：`views/*/pconfig.vue` 里的 `sd_type`（`'consul'` / `'http'`）
  与 `sd_host` 会原样提交给后端，后端据此生成 `consul_sd_configs` 或 `http_sd_configs`。改动这些页面时两个选项都要保留。
- **改已有文件用精确修改**，不要整文件重写——页面里有不少历史功能，整文件重写容易把别处的逻辑弄丢。

## 迁移对照表

### 1. 插槽

| Vue 2（原写法） | Vue 3（改成） |
|---|---|
| `<template slot-scope="scope">` | `<template #default="scope">` |
| `<template slot-scope="{row}">` | `<template #default="{ row }">` |
| `<template slot="title">` | `<template #title>` |
| `<div slot="footer" class="dialog-footer">` | `<template #footer><div class="dialog-footer">…</div></template>` |
| `<span slot="label">…</span>`（el-form-item 内） | `<template #label><span>…</span></template>` |
| `<el-dropdown-menu slot="dropdown">` | 放到 `<template #dropdown>` 里 |
| `<div slot="content">…</div>`（el-popover 内） | `<template #content><div>…</div></template>` |
| `<div slot="reference">…</div>`（el-popover 的触发元素） | `<template #reference><div>…</div></template>` |
| `<template slot="append">分钟</template>`（el-input） | `<template #append>分钟</template>` |
| `<div slot="header" class="clearfix">`（el-card） | `<template #header><div class="clearfix">…</div></template>` |

注意：`slot="footer"` 这类**非 template 元素**上的插槽，必须包一层 `<template #footer>`，不能只把属性改个名字。

### 2. 双向绑定

| 原写法 | 改成 |
|---|---|
| `<el-dialog :visible.sync="x">` | `<el-dialog v-model="x">` |
| `<pagination :page.sync="a" :limit.sync="b">` | `<pagination v-model:page="a" v-model:limit="b">` |
| `:current-page.sync` / `:page-size.sync` | `v-model:current-page` / `v-model:page-size` |

### 3. 单选/复选按钮的值（重要）

Element Plus 把绑定值的属性从 `label` 改成了 `value`（`label` 现在只表示显示文字，兼作值已被弃用）：

```html
<!-- 原 -->
<el-radio-button label="http">HTTP SD</el-radio-button>
<!-- 改成 -->
<el-radio-button value="http">HTTP SD</el-radio-button>
```

`el-radio`、`el-checkbox`（在 `el-checkbox-group` 里）同理：`label="x"` → `value="x"`。
**例外**：`<el-option :label="item" :value="item">` 的 `label` 是显示文字，**不要改**。

### 4. 图标

Element UI 的字体图标类 `el-icon-xxx` 在 Element Plus 中不存在，改成 SVG 图标组件。

**按钮上的图标**（`icon="el-icon-xxx"`）：

```html
<!-- 原 -->
<el-button type="primary" icon="el-icon-edit">新增</el-button>
<!-- 改成 -->
<el-button type="primary" :icon="Edit">新增</el-button>
```

```js
import { Edit } from '@element-plus/icons-vue'
export default {
  data() {
    return { Edit, /* …其它要在模板里用的图标 */ }
  }
}
```

**输入框的前缀/后缀图标**（`prefix-icon="el-icon-search"`）：同样改成 `:prefix-icon="Search"` 并把 `Search` 放进 `data()`。

**模板里独立使用的 `<i class="el-icon-xxx" />`**：改成

```html
<el-icon><Refresh /></el-icon>
```
（所有图标已全局注册，模板里直接写组件名即可，不用 import。）

组件名对照表见 `src/icons/element-icon-map.js` 的 `ELEMENT_ICON_MAP`，**必须查表取名，不要自己猜**。
未在 `data()` 里声明的图标在 `:icon="X"` 里用会报 undefined——每个在属性里绑定的图标都要加到 `data()` 的返回对象里。

### 5. 事件修饰符

| 原写法 | 改成 |
|---|---|
| `@keyup.enter.native="fn"` | `@keyup.enter="fn"` |
| `@click.native="fn"` | `@click="fn"` |
| `@click.native.prevent="fn"` | `@click.prevent="fn"` |

### 6. 数组删除

`this.$delete(arr, index)` 已移除，改成 `arr.splice(index, 1)`。

### 7. 表格过滤用计算属性（不要写在模板里）

原写法（每次渲染都重新过滤）：

```html
<el-table :data="all_list.filter(data => !iname || (data.name.toLowerCase().includes(iname.toLowerCase()) || data.instance.toLowerCase().includes(iname.toLowerCase())))">
```

改成：

```html
<el-table :data="filteredList">
```

```js
computed: {
  filteredList() {
    const keyword = (this.iname || '').toLowerCase()
    if (!keyword) return this.all_list
    return this.all_list.filter(data =>
      (data.name || '').toLowerCase().includes(keyword) ||
      (data.instance || '').toLowerCase().includes(keyword))
  }
}
```

**过滤条件必须与原内联表达式等价**：原来判断了哪些字段就保留哪些字段、原来有没有 `(x || '')` 的空值保护也照搬，不要增减字段。
如果原表达式有 `(data.iid || '')`、`data.tags.toString()` 等，逐一照搬并保持原有的空值处理方式。

### 8. Vuex

`import { mapGetters } from 'vuex'` → `import { mapGetters } from '@/store'`（用法不变，内部已改为 pinia）。
`this.$store.state.app.sidebar`、`this.$store.getters.token`、`this.$store.dispatch('user/logout')` **不用改**，兼容层仍然支持。

### 9. 其它

- 生命周期：`beforeDestroy` → `beforeUnmount`，`destroyed` → `unmounted`。
- `<font size="3px">` 这类废弃 HTML 标签可以保留（行为不受影响），不必特意改。
- `<el-radio-group>`、`<el-switch>`、`<el-upload>` 的 `action`/`:headers`/`:on-success` 等属性名在 Element Plus 中不变。
- `el-upload` 的 `:on-success="success"` 回调签名不变。
- `size="mini"` 在 Element Plus 中已移除，改成 `size="small"`。
- `<el-table>` 的 `slot-scope` 里用到的 `scope.$index`、`row`、`column` 不变。
- `<el-tag closable @close="fn">` 不变。
- `<el-tooltip>` 里嵌按钮时不变。
- `<el-autocomplete :fetch-suggestions="fn">` 不变。
- `v-highlightjs`、`v-clipboard:copy` 指令**不用改**（已用自研实现替代，接口一致）。
- `slot-scope="scope"` 后面用 `scope.row` 的，改成 `#default="scope"` 后 `scope.row` 照常可用。

## 新增页面时容易出错的地方

- **图标**：模板里直接写组件名即可（`<el-icon><Refresh /></el-icon>`，全部图标已全局注册）；
  但作为属性值绑定时（`:icon="Edit"`）需要在 `<script>` 里 import，并放进 `data()` 的返回对象，
  否则模板里取到的是 `undefined`。旧图标名与新组件的对照见 `src/icons/element-icon-map.js`。
- **单选 / 复选按钮**：绑定值用 `value`，不要用 `label`（`label` 在 Element Plus 里只表示显示文字，
  兼作绑定值的旧写法已弃用，3.0 会移除）。`el-option` 的 `label` 是显示文字，保持不变。
- **列表过滤**用计算属性，不要写在模板里：`:data="list.filter(...)"` 每次渲染都会重新计算。
- **状态管理**用 Pinia（`import { useXxxStore } from '@/store'`）。`this.$store.state.x`、
  `this.$store.dispatch('a/b')` 这类 Vuex 风格的调用仍可用（有兼容层），但新代码建议直接用 store。
  `import { mapGetters } from 'vuex'` 要改成 `from '@/store'`。
- **样式**：SCSS 里用 `@use`，不支持 `~@/` 前缀；环境变量用 `import.meta.env.VITE_*`，没有 `process.env`。
- **不要在模块顶层互相 import** `@/store` 与 `@/router`（会形成循环依赖：router → layout → Navbar → store → router）。
  确实需要时，在函数内部用 `await import('@/router')`。

## 检查改动

```bash
cd vue-consul
npx vite build          # 整包构建
npm run test:unit       # 单元测试
```

确认某个页面没有残留旧写法（应当没有输出）：

```bash
grep -nE 'slot="|slot-scope=|\.sync=|\$delete\(|\.native|from .vuex.|icon="el-icon-|size="mini"' src/views/xxx/yyy.vue
```
