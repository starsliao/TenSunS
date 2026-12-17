import { describe, it, expect } from 'vitest'
import { mount } from '@vue/test-utils'
import ElementPlus from 'element-plus'
import Breadcrumb from '@/components/Breadcrumb/index.vue'

// 面包屑只依赖 $route.matched（其中带 meta.title 的记录会显示出来）。
// 测试里直接提供 $route 的替身，比构造真实路由器更直接、稳定。
const mountWithMatched = matched => mount(Breadcrumb, {
  global: {
    plugins: [ElementPlus],
    mocks: {
      $route: { matched, path: '/', params: {} },
      $router: { push: () => {} }
    }
  }
})

const withTitle = (path, title, extra = {}) => ({ path, name: path, meta: { title }, ...extra })

describe('Breadcrumb.vue', () => {
  it('Dashboard 路由只显示 1 级', () => {
    const wrapper = mountWithMatched([withTitle('/dashboard', 'Dashboard', { name: 'Dashboard' })])
    const items = wrapper.findAll('.el-breadcrumb__inner').map(item => item.text())
    expect(items).toEqual(['Dashboard'])
  })

  it('第一级不是 Dashboard 时，在最前面补上 Dashboard', () => {
    const wrapper = mountWithMatched([withTitle('/menu', '菜单')])
    const items = wrapper.findAll('.el-breadcrumb__inner').map(item => item.text())
    expect(items).toEqual(['Dashboard', '菜单'])
  })

  it('没有 meta.title 的层级不显示', () => {
    const wrapper = mountWithMatched([
      withTitle('/menu', '菜单'),
      { path: '/menu/no-title', name: 'no-title', meta: {} },
      withTitle('/menu/leaf', '叶子')
    ])
    const items = wrapper.findAll('.el-breadcrumb__inner').map(item => item.text())
    expect(items).toEqual(['Dashboard', '菜单', '叶子'])
  })

  it('最后一级不可点击，其余层级是链接', () => {
    const wrapper = mountWithMatched([withTitle('/a', 'A'), withTitle('/a/b', 'B')])
    const items = wrapper.findAll('.el-breadcrumb__inner')
    expect(items).toHaveLength(3)
    // Dashboard（第一级）和 A 是链接，B 是最后一级
    expect(items.at(0).find('a').exists()).toBe(true)
    expect(items.at(1).find('a').exists()).toBe(true)
    expect(items.at(2).find('a').exists()).toBe(false)
  })

  it('redirect 为 noRedirect 的层级不可点击', () => {
    const wrapper = mountWithMatched([
      withTitle('/a', 'A'),
      withTitle('/a/b', 'B', { redirect: 'noRedirect' }),
      withTitle('/a/b/c', 'C')
    ])
    const items = wrapper.findAll('.el-breadcrumb__inner')
    expect(items.at(1).find('a').exists()).toBe(true)
    expect(items.at(2).find('a').exists()).toBe(false)
  })
})
