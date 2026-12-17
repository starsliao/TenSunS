import { describe, it, expect } from 'vitest'
import { mount } from '@vue/test-utils'
import SvgIcon from '@/components/SvgIcon/index.vue'

describe('SvgIcon.vue', () => {
  it('根据 iconClass 生成引用地址', () => {
    const wrapper = mount(SvgIcon, { props: { iconClass: 'test' } })
    expect(wrapper.find('use').attributes('href')).toBe('#icon-test')
  })

  it('外部链接的图标渲染为 div，并使用 mask 引用', () => {
    const wrapper = mount(SvgIcon, { props: { iconClass: 'https://example.com/a.svg' } })
    expect(wrapper.find('svg').exists()).toBe(false)
    expect(wrapper.find('.svg-external-icon').exists()).toBe(true)
  })

  it('默认只有 svg-icon 一个类名，可通过 className 追加', async() => {
    const wrapper = mount(SvgIcon, { props: { iconClass: 'test' } })
    expect(wrapper.classes()).toEqual(['svg-icon'])
    await wrapper.setProps({ className: 'extra' })
    expect(wrapper.classes()).toContain('extra')
    expect(wrapper.classes()).toContain('svg-icon')
  })
})
