import { createRouter, createWebHashHistory } from 'vue-router'

/* Layout */
import Layout from '@/layout'

/**
 * Note: sub-menu only appear when route children.length >= 1
 * Detail see: https://panjiachen.github.io/vue-element-admin-site/guide/essentials/router-and-nav.html
 *
 * hidden: true                   if set true, item will not show in the sidebar(default is false)
 * alwaysShow: true               if set true, will always show the root menu
 *                                if not set alwaysShow, when item has more than one children route,
 *                                it will becomes nested mode, otherwise not show the root menu
 * redirect: noRedirect           if set noRedirect will no redirect in the breadcrumb
 * name:'router-name'             the name is used by <keep-alive> (must set!!!)
 * meta : {
    roles: ['admin','editor']    control the page roles (you can set multiple roles)
    title: 'title'               the name show in sidebar and breadcrumb (recommend set)
    icon: 'svg-name'/'el-icon-x' the icon show in the sidebar
    breadcrumb: false            if set false, the item will hidden in breadcrumb(default is true)
    activeMenu: '/example/list'  if set path, the sidebar will highlight the path you set
  }
 */

/**
 * constantRoutes
 * a base page that does not have permission requirements
 * all roles can be accessed
 */
export const constantRoutes = [
  {
    path: '/login',
    component: () => import('@/views/login/index'),
    hidden: true
  },

  {
    path: '/404',
    component: () => import('@/views/404'),
    hidden: true
  },

  {
    path: '/',
    component: Layout,
    redirect: '/dashboard',
    children: [{
      path: 'dashboard',
      name: 'Dashboard',
      component: () => import('@/views/dashboard/index'),
      meta: { title: 'Dashboard', icon: 'dashboard' }
    }]
  },

  {
    path: '/consul',
    component: Layout,
    redirect: '/consul/services',
    name: 'Consul 管理',
    meta: { title: 'Consul 管理', icon: 'example' },
    children: [
      {
        path: 'hosts',
        name: 'Hosts',
        component: () => import('@/views/consul/hosts'),
        meta: { title: 'Hosts', icon: 'el-icon-school' }
      },
      {
        path: 'services',
        name: '服务组',
        component: () => import('@/views/consul/services'),
        meta: { title: '服务组', icon: 'el-icon-news' }
      },
      {
        path: 'instances',
        name: '实例管理',
        component: () => import('@/views/consul/instances'),
        meta: { title: '实例管理', icon: 'el-icon-connection' }
      }
    ]
  },
  {
    path: '/nodes',
    component: Layout,
    redirect: '/nodes/jobs',
    name: '云资源管理',
    meta: { title: '云资源管理', icon: 'el-icon-shopping-bag-2' },
    children: [
      {
        path: 'jobs',
        name: '接入云厂商',
        component: () => import('@/views/node-exporter/jobs'),
        meta: { title: '接入云厂商', icon: 'el-icon-school' }
      },
      {
        path: 'exp',
        name: '余额与到期通知',
        component: () => import('@/views/node-exporter/exp'),
        meta: { title: '余额与到期通知', icon: 'el-icon-alarm-clock' }
      },
      {
        path: 'ecs',
        name: 'ECS',
        component: () => import('@/views/node-exporter/index'),
        meta: { title: 'ECS管理', icon: 'el-icon-cpu' },
        children: [
          {
            path: 'jms',
            name: 'JumpServer',
            component: () => import('@/views/jms/index'),
            meta: { title: 'JumpServer 同步', icon: 'el-icon-copy-document' }
          },
          {
            path: 'lists',
            name: '云主机列表',
            component: () => import('@/views/node-exporter/lists'),
            meta: { title: '云主机列表', icon: 'el-icon-cloudy' }
          },
          {
            path: 'self',
            name: '自建主机管理',
            component: () => import('@/views/node-exporter/self'),
            meta: { title: '自建主机管理', icon: 'el-icon-s-platform' }
          },
          {
            path: 'pconfig',
            name: 'node-pconfig',
            component: () => import('@/views/node-exporter/pconfig'),
            meta: { title: 'Prometheus 配置', icon: 'el-icon-set-up' }
          },
          {
            path: 'rules',
            name: 'node-rules',
            component: () => import('@/views/node-exporter/rules'),
            meta: { title: '告警规则', icon: 'el-icon-bell' }
          },
          {
            path: 'grafana',
            name: 'node-grafana',
            component: () => import('@/views/node-exporter/grafana'),
            meta: { title: 'Grafana 看板', icon: 'el-icon-data-line' }
          }
        ]
      },
      {
        path: 'rds',
        name: 'RDS',
        component: () => import('@/views/rds/index'),
        meta: { title: 'MySQL管理', icon: 'el-icon-coin' },
        children: [
          {
            path: 'lists',
            name: '云MySQL列表',
            component: () => import('@/views/rds/lists'),
            meta: { title: '云MySQL列表', icon: 'el-icon-cloudy' }
          },
          {
            path: 'self',
            name: '自建MySQL管理',
            component: () => import('@/views/rds/self'),
            meta: { title: '自建MySQL管理', icon: 'el-icon-s-platform' }
          },
          {
            path: 'pconfig',
            name: 'rds-pconfig',
            component: () => import('@/views/rds/pconfig'),
            meta: { title: 'Prometheus 配置', icon: 'el-icon-set-up' }
          },
          {
            path: 'rules',
            name: 'rds-rules',
            component: () => import('@/views/rds/rules'),
            meta: { title: '告警规则', icon: 'el-icon-bell' }
          },
          {
            path: 'grafana',
            name: 'rds-grafana',
            component: () => import('@/views/rds/grafana'),
            meta: { title: 'Grafana 看板', icon: 'el-icon-data-line' }
          }
        ]
      },
      {
        path: 'redis',
        name: 'REDIS',
        component: () => import('@/views/redis/index'),
        meta: { title: 'REDIS管理', icon: 'el-icon-guide' },
        children: [
          {
            path: 'lists',
            name: '云REDIS列表',
            component: () => import('@/views/redis/lists'),
            meta: { title: '云REDIS列表', icon: 'el-icon-cloudy' }
          },
          {
            path: 'self',
            name: '自建REDIS管理',
            component: () => import('@/views/redis/self'),
            meta: { title: '自建REDIS管理', icon: 'el-icon-s-platform' }
          },
          {
            path: 'pconfig',
            name: 'redis-pconfig',
            component: () => import('@/views/redis/pconfig'),
            meta: { title: 'Prometheus 配置', icon: 'el-icon-set-up' }
          },
          {
            path: 'rules',
            name: 'redis-rules',
            component: () => import('@/views/redis/rules'),
            meta: { title: '告警规则', icon: 'el-icon-bell' }
          },
          {
            path: 'grafana',
            name: 'redis-grafana',
            component: () => import('@/views/redis/grafana'),
            meta: { title: 'Grafana 看板', icon: 'el-icon-data-line' }
          }
        ]
      },
      {
        path: 'kafka',
        name: 'KAFKA',
        component: () => import('@/views/kafka/index'),
        meta: { title: 'KAFKA管理', icon: 'el-icon-s-operation' },
        children: [
          {
            path: 'lists',
            name: '云KAFKA列表',
            component: () => import('@/views/kafka/lists'),
            meta: { title: '云KAFKA列表', icon: 'el-icon-cloudy' }
          },
          {
            path: 'self',
            name: '自建KAFKA管理',
            component: () => import('@/views/kafka/self'),
            meta: { title: '自建KAFKA管理', icon: 'el-icon-s-platform' }
          },
          {
            path: 'pconfig',
            name: 'kafka-pconfig',
            component: () => import('@/views/kafka/pconfig'),
            meta: { title: 'Prometheus 配置', icon: 'el-icon-set-up' }
          },
          {
            path: 'rules',
            name: 'kafka-rules',
            component: () => import('@/views/kafka/rules'),
            meta: { title: '告警规则', icon: 'el-icon-bell' }
          },
          {
            path: 'grafana',
            name: 'kafka-grafana',
            component: () => import('@/views/kafka/grafana'),
            meta: { title: 'Grafana 看板', icon: 'el-icon-data-line' }
          }
        ]
      },
      {
        path: 'es',
        name: 'ES',
        component: () => import('@/views/es/index'),
        meta: { title: 'ES管理', icon: 'el-icon-search' },
        children: [
          {
            path: 'lists',
            name: '云ES列表',
            component: () => import('@/views/es/lists'),
            meta: { title: '云ES列表', icon: 'el-icon-cloudy' }
          },
          {
            path: 'self',
            name: '自建ES管理',
            component: () => import('@/views/es/self'),
            meta: { title: '自建ES管理', icon: 'el-icon-s-platform' }
          },
          {
            path: 'pconfig',
            name: 'es-pconfig',
            component: () => import('@/views/es/pconfig'),
            meta: { title: 'Prometheus 配置', icon: 'el-icon-set-up' }
          },
          {
            path: 'rules',
            name: 'es-rules',
            component: () => import('@/views/es/rules'),
            meta: { title: '告警规则', icon: 'el-icon-bell' }
          },
          {
            path: 'grafana',
            name: 'es-grafana',
            component: () => import('@/views/es/grafana'),
            meta: { title: 'Grafana 看板', icon: 'el-icon-data-line' }
          }
        ]
      },
      {
        path: 'lightserver',
        name: 'LIGHTSERVER',
        component: () => import('@/views/lightserver/index'),
        meta: { title: '轻量服务器管理', icon: 'el-icon-monitor' },
        children: [
          {
            path: 'lists',
            name: '云轻量服务器列表',
            component: () => import('@/views/lightserver/lists'),
            meta: { title: '云轻量服务器列表', icon: 'el-icon-cloudy' }
          },
          {
            path: 'pconfig',
            name: 'lightserver-pconfig',
            component: () => import('@/views/lightserver/pconfig'),
            meta: { title: 'Prometheus 配置', icon: 'el-icon-set-up' }
          },
          {
            path: 'rules',
            name: 'lightserver-rules',
            component: () => import('@/views/lightserver/rules'),
            meta: { title: '告警规则', icon: 'el-icon-bell' }
          },
          {
            path: 'grafana',
            name: 'lightserver-grafana',
            component: () => import('@/views/lightserver/grafana'),
            meta: { title: 'Grafana 看板', icon: 'el-icon-data-line' }
          }
        ]
      }
    ]
  },
  {
    path: '/blackbox',
    component: Layout,
    redirect: '/blackbox/index',
    name: '站点与接口监控',
    meta: { title: '站点与接口监控', icon: 'tree' },
    children: [
      {
        path: 'index',
        name: '站点管理',
        component: () => import('@/views/blackbox/index'),
        meta: { title: '站点管理', icon: 'el-icon-s-order' }
      },
      {
        path: 'bconfig',
        name: 'Blackbox 配置',
        component: () => import('@/views/blackbox/bconfig'),
        meta: { title: 'Blackbox 配置', icon: 'el-icon-c-scale-to-original' }
      },
      {
        path: 'pconfig',
        name: 'Prometheus 配置',
        component: () => import('@/views/blackbox/pconfig'),
        meta: { title: 'Prometheus 配置', icon: 'el-icon-set-up' }
      },
      {
        path: 'rules',
        name: '告警规则',
        component: () => import('@/views/blackbox/rules'),
        meta: { title: '告警规则', icon: 'el-icon-bell' }
      },
      {
        path: 'grafana',
        name: 'Grafana 看板',
        component: () => import('@/views/blackbox/grafana'),
        meta: { title: 'Grafana 看板', icon: 'el-icon-data-line' }
      }
    ]
  },
  {
    path: '/avd',
    component: Layout,
    children: [{
      path: 'index',
      name: '漏洞通知',
      component: () => import('@/views/avd/index'),
      meta: { title: '漏洞通知', icon: 'el-icon-chat-line-square' }
    }]
  },
  {
    path: '/settings',
    component: Layout,
    redirect: '/settings/logo',
    name: '系统设置',
    meta: { title: '系统设置', icon: 'el-icon-setting' },
    children: [
      {
        path: 'logo',
        name: '自定义登录页',
        component: () => import('@/views/ldap/logo'),
        meta: { title: '自定义登录页', icon: 'el-icon-ice-cream' }
      },
      {
        path: 'ldap',
        name: '统一认证',
        component: () => import('@/views/ldap/index'),
        meta: { title: '统一认证', icon: 'el-icon-lock' }
      },
      {
        path: 'user',
        name: '用户管理',
        component: () => import('@/views/ldap/user'),
        meta: { title: '用户管理', icon: 'el-icon-user' }
      }
    ]
  },
  {
    path: '/link',
    component: Layout,
    meta: { title: '快速链接', icon: 'link' },
    children: [
      {
        path: 'https://github.com/starsliao/TenSunS#%E7%89%B9%E5%88%AB%E9%B8%A3%E8%B0%A2',
        meta: { title: '赞赏与鸣谢', icon: 'el-icon-cold-drink' }
      },
      {
        path: 'https://starsl.cn',
        meta: { title: 'StarsL.cn', icon: 'el-icon-s-custom' }
      },
      {
        path: 'https://github.com/starsliao?tab=repositories',
        meta: { title: '我的 Github', icon: 'el-icon-star-off' }
      },
      {
        path: 'https://grafana.com/orgs/starsliao/dashboards',
        meta: { title: '我的 Grafana', icon: 'el-icon-odometer' }
      },
      {
        path: 'https://starsl.cn/static/img/thanks.png',
        meta: { title: '我的公众号', icon: 'el-icon-chat-dot-round' }
      },
      {
        path: 'https://element.eleme.cn/#/zh-CN/component/icon',
        meta: { title: 'Element', icon: 'el-icon-eleme' }
      }

    ]
  },

  // 404 page must be placed at the end !!!
  { path: '/:pathMatch(.*)*', redirect: '/404', hidden: true }
]

// 项目使用 hash 模式（与原 vue-cli 版本一致），nginx 无需额外的 history 回退配置
function buildRouter() {
  return createRouter({
    history: createWebHashHistory(),
    scrollBehavior: () => ({ top: 0 }),
    routes: constantRoutes
  })
}

const router = buildRouter()

/**
 * 重置路由：移除运行期间动态添加的路由，恢复到初始的 constantRoutes。
 * 原 Vuex 版本通过替换 router.matcher 实现，Vue Router 新版不再支持，改用 removeRoute。
 */
export function resetRouter() {
  const initialNames = new Set(collectRouteNames(constantRoutes))
  for (const route of router.getRoutes()) {
    if (route.name && !initialNames.has(route.name)) {
      router.removeRoute(route.name)
    }
  }
}

function collectRouteNames(routes, names = new Set()) {
  for (const route of routes) {
    if (route.name) names.add(route.name)
    if (route.children) collectRouteNames(route.children, names)
  }
  return names
}

export default router
