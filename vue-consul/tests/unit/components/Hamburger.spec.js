import { describe, it, expect, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import Hamburger from '@/components/Hamburger/index.vue'

describe('Hamburger.vue', () => {
  it('点击时触发 toggleClick 事件', async() => {
    const wrapper = mount(Hamburger)
    // Vue 3 移除了 $on，改为监听组件触发的 toggleClick 事件
    await wrapper.find('.hamburger').trigger('click')
    expect(wrapper.emitted('toggleClick')).toHaveLength(1)
  })

  it('isActive 为 true 时带 is-active 类', async() => {
    const wrapper = mount(Hamburger, { props: { isActive: true } })
    expect(wrapper.find('.hamburger').classes()).toContain('is-active')
    await wrapper.setProps({ isActive: false })
    expect(wrapper.find('.hamburger').classes()).not.toContain('is-active')
  })
})
