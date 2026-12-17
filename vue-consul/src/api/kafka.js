import request from '@/utils/request-ops'

export function getResList(job_id) {
  return request({
    url: '/api/nodes/res',
    method: 'get',
    params: { job_id }
  })
}

export function getJobKafka() {
  return request({
    url: '/api/kafka/jobkafka',
    method: 'get'
  })
}

export function getKafkaServicesList() {
  return request({
    url: '/api/kafka/kafka_services',
    method: 'get'
  })
}

export function getKafkaConfig(services_dict) {
  return request({
    url: '/api/kafka/kafkapconfig',
    method: 'post',
    data: { services_dict }
  })
}
export function getKafkaRules() {
  return request({
    url: '/api/kafka/kafkarules',
    method: 'get'
  })
}

export function postCstKafka(cst_kafka_dict) {
  return request({
    url: '/api/kafka/cstkafka',
    method: 'post',
    data: { cst_kafka_dict }
  })
}

export function getCstKafkaConfig(iid) {
  return request({
    url: '/api/kafka/cstkafkaconf',
    method: 'get',
    params: { iid }
  })
}

export function getCstKafkaList(jobkafka_name, checked) {
  return request({
    url: '/api/kafka/cstkafkalist',
    method: 'get',
    params: { jobkafka_name, checked }
  })
}
