import request from '@/utils/request-ops'

export function getResList(job_id) {
  return request({
    url: '/api/nodes/res',
    method: 'get',
    params: { job_id }
  })
}

export function getJobLightserver() {
  return request({
    url: '/api/lightserver/joblightserver',
    method: 'get'
  })
}

export function getLightserverServicesList() {
  return request({
    url: '/api/lightserver/lightserver_services',
    method: 'get'
  })
}

export function getLightserverConfig(services_dict) {
  return request({
    url: '/api/lightserver/lightserverpconfig',
    method: 'post',
    data: { services_dict }
  })
}

export function getLightserverRules() {
  return request({
    url: '/api/lightserver/lightserverrules',
    method: 'get'
  })
}

export function postCstLightserver(cst_lightserver_dict) {
  return request({
    url: '/api/lightserver/cstlightserver',
    method: 'post',
    data: { cst_lightserver_dict }
  })
}

export function getCstLightserverConfig(iid) {
  return request({
    url: '/api/lightserver/cstlightserverconf',
    method: 'get',
    params: { iid }
  })
}

export function getCstLightserverList(joblightserver_name, checked) {
  return request({
    url: '/api/lightserver/cstlightserverlist',
    method: 'get',
    params: { joblightserver_name, checked }
  })
}