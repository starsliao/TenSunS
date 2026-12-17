from flask import Blueprint
from flask_restful import reqparse, Resource, Api
from flask_apscheduler import APScheduler
import traceback
#import sys
#sys.path.append("..")
from units import token_auth,consul_kv,gen_config,consul_svc
from units.config_log import *
blueprint = Blueprint('es',__name__)
api = Api(blueprint)

parser = reqparse.RequestParser()
parser.add_argument('job_id',type=str)
parser.add_argument('services_dict',type=dict)
parser.add_argument('cst_es_dict',type=dict)
parser.add_argument('iid',type=str)
parser.add_argument('jobes_name',type=str)
parser.add_argument('checked',type=str)

class Es(Resource):
    decorators = [token_auth.auth.login_required]
    def get(self, stype):
        job_id = parser.parse_args()['job_id']
        if stype == 'jobes':
            jobes = consul_kv.get_keys_list('ConsulManager/jobs')
            jobes_list = [i.split('/jobs/')[1] for i in jobes if '/es/' in i]
            return {'code': 20000,'jobes':jobes_list}
        elif stype == 'es_services':
            jobes = consul_kv.get_keys_list('ConsulManager/jobs')
            jobes_list = [i.split('/jobs/')[1] for i in jobes if '/es/' in i]
            services_list = []
            for i in jobes_list:
                serivces = i.split("/")
                services_list.append(f'{serivces[0]}_{serivces[1]}_{serivces[2]}')
            return {'code': 20000,'services_list': sorted(set(services_list))}
        elif stype == 'esrules':
            return gen_config.get_esrules()
        elif stype == 'cstesconf':
            args = parser.parse_args()
            iid = args['iid']
            cst_es_config = consul_kv.get_value(f'ConsulManager/assets/sync_es_custom/{iid}')
            cst_es_config.update({'iid': iid,'ipswitch': False,'portswitch': False,'exporterswitch': False})
            if 'ip' in cst_es_config and cst_es_config['ip'] != '':
                cst_es_config['ipswitch'] = True
            if 'port' in cst_es_config and cst_es_config['port'] != '':
                cst_es_config['portswitch'] = True
            if 'exporter' in cst_es_config and cst_es_config['exporter'] != '':
                cst_es_config['exporterswitch'] = True
            return {'code': 20000, 'cst_es': cst_es_config}
        elif stype == 'csteslist':
            args = parser.parse_args()
            jobes_name = args['jobes_name']
            checked = args['checked']
            cst_es_dict = consul_kv.get_kv_dict('ConsulManager/assets/sync_es_custom/')
            cst_es_keylist = [k.split('/')[-1] for k,v in cst_es_dict.items() if v != {}]
            if jobes_name == '' or jobes_name is None:
                return {'code': 20000, 'res_list': []}
            es_info = consul_kv.get_res_services(jobes_name)
            if 'res_list' not in es_info:
                return es_info
            if checked == 'false':
                return es_info
            else:
                cst_es_list = [i for i in es_info['res_list'] if i['iid'] in cst_es_keylist]
                return {'code': 20000, 'res_list': cst_es_list}

    def post(self, stype):
        if stype == 'espconfig':
            args = parser.parse_args()
            services_dict = args['services_dict']
            if services_dict.get('sd_type') == 'http':
                return gen_config.es_http_sd_config(services_dict['services_list'], services_dict.get('sd_host',''))
            return gen_config.es_config(services_dict['services_list'])
        elif stype == 'cstes':
            args = parser.parse_args()
            cst_es_dict = args['cst_es_dict']
            consul_es_cst = {}
            iid = cst_es_dict['iid']
            try:
                sid_info = consul_svc.get_sid(iid)
                if sid_info.get('code') != 20000:
                    return {'code': 50000, 'data': '实例不存在，请先同步所属数据源！'}
                sid_dict = sid_info['instance']
                if cst_es_dict['portswitch'] and cst_es_dict['port'] != '':
                    consul_es_cst['port'] = int(cst_es_dict['port'])
                    sid_dict['Port'] = consul_es_cst['port']
                if cst_es_dict['ipswitch'] and cst_es_dict['ip'] != '':
                    consul_es_cst['ip'] = cst_es_dict['ip']
                    sid_dict['Address'] = consul_es_cst['ip']
                if cst_es_dict['exporterswitch'] and cst_es_dict['exporter'] != '':
                    consul_es_cst['exporter'] = cst_es_dict['exporter']
                consul_kv.put_kv(f'ConsulManager/assets/sync_es_custom/{iid}',consul_es_cst)
                del sid_dict['Weights']
                del sid_dict['ContentHash']
                del sid_dict['Datacenter']
                sid_dict['name'] = sid_dict.pop('Service')
                sid_dict['Meta']['instance'] = f"{sid_dict['Address']}:{sid_dict['Port']}"
                sid_dict['Meta']['exporter'] = consul_es_cst.get('exporter') or ''
                sid_dict["check"] = { "tcp": sid_dict['Meta']['instance'],"interval": "60s" }
                consul_svc.del_sid(iid)
                consul_svc.add_sid(sid_dict)
                return {'code': 20000, 'data': '自定义实例信息修改成功！'}
            except Exception as e:
                logger.error(f'{e}\n{traceback.format_exc()}')
                return {'code': 50000, "data": '提交自定义实例信息格式错误！'}

api.add_resource(Es, '/api/es/<stype>')
