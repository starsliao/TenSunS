# Vue 2 + Element UI → Vue 3 + Element Plus 页面迁移指南

本文件是迁移 `src/views/**/*.vue` 时的**唯一规则来源**。脚手架（入口、路由、store、公共组件、指令、图标）已经迁移完成并通过构建，你只需要按本指南改页面。

## 铁律

1. **保留 Prometheus HTTP SD 功能**（另一个工具 codex 完成的工作，用户明确要求不能弄坏）。
   识别标志：`sd_type`、`sd_host`、`HTTP SD`、`http_sd_configs`、`/api/sd/`、`sd_host`。
   页面里这类逻辑（数据字段、`v-if="sd_type === 'http'"`、提交给后端的 `sd_type`/`sd_host`）**一个字都不要改语义**，只做语法层面的迁移。
2. **只做语法迁移，不改行为**：文案、接口路径、请求参数、字段名、交互流程、校验规则全部保持不变。
3. **只改分配给你的文件**。发现别的文件有问题，写进返回结果，不要动手。
4. 不要 `git commit` / `git checkout` / `git stash`。提交由主流程统一做。
5. 用精确编辑（Edit）改，不要整文件重写——整文件重写最容易丢掉别人的代码。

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

### 3. 单选/复选按钮的值（**重要，涉及 HTTP SD**）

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

### 7. 表格内联过滤 → 计算属性（性能优化，用户要求的）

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

## 自检（改完每个文件都要做）

```bash
cd vue-consul
npx vite build 2>&1 | grep -E "error|Error|✗" | head -20
```

构建会输出第一个遇到的错误。**只关注属于你负责文件的错误**；别的文件的错误是别的代理正在处理，忽略即可（但如果构建卡在别人的文件上导致你的文件没被检查到，用下面的方式单独验证）。

单独验证一个文件能否被正确编译（推荐，不受别的文件影响）：

```bash
node -e "
const { parse, compileTemplate, compileScript } = require('@vue/compiler-sfc');
const fs = require('fs');
const file = process.argv[1];
const src = fs.readFileSync(file, 'utf8');
const { descriptor, errors } = parse(src, { filename: file });
if (errors.length) { console.log('PARSE 错误:', errors); process.exit(1) }
const s = compileScript(descriptor, { id: 'x' });
const t = compileTemplate({ source: descriptor.template.content, filename: file, id: 'x' });
if (t.errors.length) { console.log('TEMPLATE 错误:', t.errors.map(e => String(e))); process.exit(1) }
console.log('OK:', file);
" src/views/xxx/yyy.vue
```

注意：项目是 `"type": "module"`，上面用 `require` 的 `node -e` 需要改成 `node --input-type=commonjs -e "…"` 或者把脚本存成 `.cjs` 文件再运行。

另外用下面的检查确认没有遗漏（应当输出 0）：

```bash
grep -cE 'slot="|slot-scope=|\.sync=|\$delete\(|\.native|from .vuex.|icon="el-icon-|prefix-icon="el-icon-|size="mini"' src/views/xxx/yyy.vue
```

## 返回结果

完成后返回一段简短的中文说明：改了哪些文件、每类改动各几处、有没有拿不准的地方、有没有发现别的文件的问题、有没有任何可能影响 HTTP SD 功能的改动（理想情况下是「无语义改动，仅 label→value」）。
