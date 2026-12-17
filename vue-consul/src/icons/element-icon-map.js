import * as ElementPlusIcons from '@element-plus/icons-vue'

/**
 * Element UI（Vue 2）用的是字体图标类名 el-icon-xxx，
 * Element Plus 改成了 SVG 图标组件，这里维护两者的对应关系。
 * 键：原来的 el-icon-xxx 名；值：@element-plus/icons-vue 的导出名。
 */
export const ELEMENT_ICON_MAP = {
  'el-icon-alarm-clock': 'Clock',
  'el-icon-bell': 'Bell',
  'el-icon-caret-bottom': 'CaretBottom',
  'el-icon-chat-dot-round': 'ChatDotRound',
  'el-icon-chat-line-square': 'ChatLineSquare',
  'el-icon-check': 'Check',
  'el-icon-circle-plus-outline': 'CirclePlus',
  'el-icon-close': 'Close',
  'el-icon-cloudy': 'Cloudy',
  'el-icon-coin': 'Coin',
  'el-icon-cold-drink': 'ColdDrink',
  'el-icon-connection': 'Link',
  'el-icon-copy-document': 'CopyDocument',
  'el-icon-cpu': 'Cpu',
  'el-icon-c-scale-to-original': 'ScaleToOriginal',
  'el-icon-data-line': 'DataLine',
  'el-icon-delete': 'Delete',
  'el-icon-document-copy': 'DocumentCopy',
  'el-icon-download': 'Download',
  'el-icon-edit': 'Edit',
  'el-icon-eleme': 'Eleme',
  'el-icon-guide': 'Guide',
  'el-icon-ice-cream': 'IceCream',
  'el-icon-info': 'InfoFilled',
  'el-icon-lock': 'Lock',
  'el-icon-magic-stick': 'MagicStick',
  'el-icon-minus': 'Minus',
  'el-icon-monitor': 'Monitor',
  'el-icon-news': 'Notification',
  'el-icon-odometer': 'Odometer',
  'el-icon-plus': 'Plus',
  'el-icon-question': 'QuestionFilled',
  'el-icon-refresh': 'Refresh',
  'el-icon-refresh-left': 'RefreshLeft',
  'el-icon-s-custom': 'Avatar',
  'el-icon-s-operation': 'Operation',
  'el-icon-s-order': 'Ticket',
  'el-icon-s-platform': 'Platform',
  'el-icon-s-promotion': 'Promotion',
  'el-icon-school': 'School',
  'el-icon-search': 'Search',
  'el-icon-set-up': 'SetUp',
  'el-icon-setting': 'Setting',
  'el-icon-shopping-bag-2': 'ShoppingBag',
  'el-icon-star-off': 'Star',
  'el-icon-upload2': 'Upload',
  'el-icon-user': 'User',
  'el-icon-view': 'View',
  'el-icon-warning': 'Warning',
  'el-icon-x': 'Close'
}

const MISSING = 'QuestionFilled'

/**
 * 把 el-icon-xxx 转成对应的 Element Plus 图标组件。
 * 传入的若已是组件（或非 el-icon 名称）则原样返回。
 */
export function resolveElementIcon(name) {
  if (!name || typeof name !== 'string') return name
  const key = name.trim().split(/\s+/).find(item => ELEMENT_ICON_MAP[item])
  if (!key) return undefined
  return ElementPlusIcons[ELEMENT_ICON_MAP[key]] || ElementPlusIcons[MISSING]
}

export function hasElementIcon(name) {
  return typeof name === 'string' && name.trim().split(/\s+/).some(item => item in ELEMENT_ICON_MAP)
}

export default ElementPlusIcons
