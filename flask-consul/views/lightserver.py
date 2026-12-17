from flask import Blueprint
from flask_restful import reqparse, Resource, Api
from flask_apscheduler import APScheduler
import traceback
#import sys
#sys.path.append("..")
from units import token_auth,consul_kv,gen_config,consul_svc
from units.config_log import *
blueprint = Blueprint('lightserver',__name__)
api = Api(blueprint)

parser = reqparse.RequestParser()
parser.add_argument('job_id',type=str)
parser.add_argument('services_dict',type=dict)
parser.add_argument('cst_lightserver_dict',type=dict)
parser.add_argument('iid',type=str)
parser.add_argument('joblightserver_name',type=str)
parser.add_argument('checked',type=str)

class Lightserver(Resource):
    decorators = [token_auth.auth.login_required]
    def get(self, stype):
        job_id = parser.parse_args()['job_id']
        if stype == 'joblightserver':
            joblightserver = consul_kv.get_keys_list('ConsulManager/jobs')
            joblightserver_list = [i.split('/jobs/')[1] for i in joblightserver if '/lightserver/' in i]
            return {'code': 20000,'joblightserver':joblightserver_list}
        elif stype == 'lightserver_services':
            joblightserver = consul_kv.get_keys_list('ConsulManager/jobs')
            joblightserver_list = [i.split('/jobs/')[1] for i in joblightserver if '/lightserver/' in i]
            services_list = []
            for i in joblightserver_list:
                serivces = i.split("/")
                services_list.append(f'{serivces[0]}_{serivces[1]}_{serivces[2]}')
            return {'code': 20000,'services_list': sorted(set(services_list))}
        elif stype == 'lightserverrules':
            return gen_config.get_rules()
        elif stype == 'cstlightserverconf':
            args = parser.parse_args()
            iid = args['iid']
            cst_lightserver_config = consul_kv.get_value(f'ConsulManager/assets/sync_lightserver_custom/{iid}')
            cst_lightserver_config.update({'iid': iid,'ipswitch': False,'portswitch': False})
            if 'ip' in cst_lightserver_config and cst_lightserver_config['ip'] != '':
                cst_lightserver_config['ipswitch'] = True
            if 'port' in cst_lightserver_config and cst_lightserver_config['port'] != '':
                cst_lightserver_config['portswitch'] = True
            return {'code': 20000, 'cst_lightserver': cst_lightserver_config}
        elif stype == 'cstlightserverlist':
            args = parser.parse_args()
            joblightserver_name = args['joblightserver_name']
            checked = args['checked']
            cst_lightserver_dict = consul_kv.get_kv_dict('ConsulManager/assets/sync_lightserver_custom/')
            cst_lightserver_keylist = [k.split('/')[-1] for k,v in cst_lightserver_dict.items() if v != {}]
            if joblightserver_name == '' or joblightserver_name is None:
                return {'code': 20000, 'res_list': []}
            lightserver_info = consul_kv.get_res_services(joblightserver_name)
            if 'res_list' not in lightserver_info:
                return lightserver_info
            if checked == 'false':
                return lightserver_info
            else:
                cst_lightserver_list = [i for i in lightserver_info['res_list'] if i['iid'] in cst_lightserver_keylist]
                return {'code': 20000, 'res_list': cst_lightserver_list}

    def post(self, stype):
        if stype == 'lightserverpconfig':
            args = parser.parse_args()
            services_dict = args['services_dict']
            if services_dict.get('sd_type') == 'http':
                return gen_config.lightserver_http_sd_config(services_dict['services_list'], services_dict.get('ostype_list', []), services_dict.get('sd_host',''))
            return gen_config.ecs_config(services_dict['services_list'], services_dict.get('ostype_list', []))
        elif stype == 'cstlightserver':
            args = parser.parse_args()
            cst_lightserver_dict = args['cst_lightserver_dict']
            consul_lightserver_cst = {}
            iid = cst_lightserver_dict['iid']
            try:
                sid_info = consul_svc.get_sid(iid)
                if sid_info.get('code') != 20000:
                    return {'code': 50000, 'data': '实例不存在，请先同步所属数据源！'}
                sid_dict = sid_info['instance']
                if cst_lightserver_dict['portswitch'] and cst_lightserver_dict['port'] != '':
                    consul_lightserver_cst['port'] = int(cst_lightserver_dict['port'])
                    sid_dict['Port'] = consul_lightserver_cst['port']
                if cst_lightserver_dict['ipswitch'] and cst_lightserver_dict['ip'] != '':
                    consul_lightserver_cst['ip'] = cst_lightserver_dict['ip']
                    sid_dict['Address'] = consul_lightserver_cst['ip']
                consul_kv.put_kv(f'ConsulManager/assets/sync_lightserver_custom/{iid}',consul_lightserver_cst)
                del sid_dict['Weights']
                del sid_dict['ContentHash']
                del sid_dict['Datacenter']
                sid_dict['name'] = sid_dict.pop('Service')
                sid_dict['Meta']['instance'] = f"{sid_dict['Address']}:{sid_dict['Port']}"
                sid_dict["check"] = { "tcp": sid_dict['Meta']['instance'],"interval": "60s" }
                consul_svc.del_sid(iid)
                consul_svc.add_sid(sid_dict)
                return {'code': 20000, 'data': '自定义实例信息修改成功！'}
            except Exception as e:
                logger.error(f'{e}\n{traceback.format_exc()}')
                return {'code': 50000, "data": '提交自定义实例信息格式错误！'}

api.add_resource(Lightserver, '/api/lightserver/<stype>')
