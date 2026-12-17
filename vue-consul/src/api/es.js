import request from '@/utils/request-ops'

export function getResList(job_id) {
  return request({
    url: '/api/nodes/res',
    method: 'get',
    params: { job_id }
  })
}

export function getJobEs() {
  return request({
    url: '/api/es/jobes',
    method: 'get'
  })
}

export function getEsServicesList() {
  return request({
    url: '/api/es/es_services',
    method: 'get'
  })
}

export function getEsConfig(services_dict) {
  return request({
    url: '/api/es/espconfig',
    method: 'post',
    data: { services_dict }
  })
}
export function getEsRules() {
  return request({
    url: '/api/es/esrules',
    method: 'get'
  })
}

export function postCstEs(cst_es_dict) {
  return request({
    url: '/api/es/cstes',
    method: 'post',
    data: { cst_es_dict }
  })
}

export function getCstEsConfig(iid) {
  return request({
    url: '/api/es/cstesconf',
    method: 'get',
    params: { iid }
  })
}

export function getCstEsList(jobes_name, checked) {
  return request({
    url: '/api/es/csteslist',
    method: 'get',
    params: { jobes_name, checked }
  })
}
