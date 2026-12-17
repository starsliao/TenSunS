#!/usr/bin/python3
"""批量导入：把表格/CSV 文件里的监控目标注册到 Consul。"""
import csv
import datetime
import re
import sys
from io import BytesIO, StringIO

import requests
import json
import traceback

import openpyxl

sys.path.append("..")
from config import consul_token, consul_url
from units.config_log import *

# 不做特殊字符清洗的列：第 6 列（索引 5，实例 IP:端口），以及 Kafka/ES 的第 8 列（索引 7，Exporter 地址）
def _no_clean_columns(imptype):
    no_clean = [5]
    if imptype in ('selfkafka', 'selfes'):
        no_clean.append(7)
    return no_clean

# 特殊字符清洗规则：空格、方括号、反引号、~!#$^/&*=|"{}':;? 以及制表符、换行符，统一替换成下划线。
# （原写法 r'[[ \]...]' 会被 Python 提示「嵌套集合」，这里显式转义方括号，匹配的字符集不变。）
_CLEAN_PATTERN = re.compile(r'[\[\] `~!\\#$^/&*=|"{}\':;?\t\n]')


def importconsul(row, imptype):
    try:
        if imptype == 'blackbox':
            module, company, project, env, name, instance = row
            data = {
                "id": f"{module}/{company}/{project}/{env}@{name}",
                "name": 'blackbox_exporter',
                "tags": [module],
                "Meta": {'module': module, 'company': company, 'project': project,
                         'env': env, 'name': name, 'instance': instance}
            }
        elif imptype == 'selfnode':
            vendor, account, region, group, name, instance, os = row
            logger.info(row)
            sid = f"{vendor}/{account}/{region}/{group}@{name}"
            ip = instance.split(':')[0]
            port = instance.split(':')[1]
            data = {
                "id": sid,
                "name": 'selfnode_exporter',
                'Address': ip,
                'port': int(port),
                "tags": [vendor, os],
                "Meta": {'vendor': vendor, 'account': account, 'region': region, 'group': group,
                         'name': name, 'instance': instance, 'os': os},
                #"check": {"tcp": instance,"interval": "60s"}
            }
        elif imptype == 'selfrds':
            vendor, account, region, group, name, instance, os = row
            logger.info(row)
            sid = f"{vendor}/{account}/{region}/{group}@{name}@rds"
            ip = instance.split(':')[0]
            port = instance.split(':')[1]
            data = {
                "id": sid,
                "name": 'selfrds_exporter',
                'Address': ip,
                'port': int(port),
                "tags": [vendor, os],
                "Meta": {'vendor': vendor, 'account': account, 'region': region, 'group': group,
                         'name': name, 'instance': instance, 'os': os},
                "check": {"tcp": instance, "interval": "60s"}
            }
        elif imptype == 'selfredis':
            vendor, account, region, group, name, instance, os = row
            logger.info(row)
            sid = f"{vendor}/{account}/{region}/{group}@{name}@redis"
            ip = instance.split(':')[0]
            port = instance.split(':')[1]
            data = {
                "id": sid,
                "name": 'selfredis_exporter',
                'Address': ip,
                'port': int(port),
                "tags": [vendor, os],
                "Meta": {'vendor': vendor, 'account': account, 'region': region, 'group': group,
                         'name': name, 'instance': instance, 'os': os},
                "check": {"tcp": instance, "interval": "60s"}
            }
        elif imptype == 'selfkafka':
            vendor, account, region, group, name, instance, ver, exporter = row
            if not exporter:
                raise ValueError('Exporter不能为空')
            logger.info(row)
            sid = f"{vendor}/{account}/{region}/{group}@{name}@kafka"
            ip = instance.split(':')[0]
            port = instance.split(':')[1]
            data = {
                "id": sid,
                "name": 'selfkafka_exporter',
                'Address': ip,
                'port': int(port),
                "tags": [vendor, ver],
                "Meta": {'vendor': vendor, 'account': account, 'region': region, 'group': group,
                         'name': name, 'instance': instance, 'ver': ver, 'exporter': exporter},
                "check": {"tcp": instance, "interval": "60s"}
            }
        elif imptype == 'selfes':
            vendor, account, region, group, name, instance, ver, exporter = row
            if not exporter:
                raise ValueError('Exporter不能为空')
            logger.info(row)
            sid = f"{vendor}/{account}/{region}/{group}@{name}@es"
            ip = instance.split(':')[0]
            port = instance.split(':')[1]
            data = {
                "id": sid,
                "name": 'selfes_exporter',
                'Address': ip,
                'port': int(port),
                "tags": [vendor, ver],
                "Meta": {'vendor': vendor, 'account': account, 'region': region, 'group': group,
                         'name': name, 'instance': instance, 'ver': ver, 'exporter': exporter},
                "check": {"tcp": instance, "interval": "60s"}
            }
    except Exception as e:
        logger.error(f"【import】导入失败,{e}\n{traceback.format_exc()}")
        return {"code": 50000, "data": f"导入内容格式异常！{row}"}
    headers = {'X-Consul-Token': consul_token}

    reg = requests.put(f"{consul_url}/agent/service/register", headers=headers, data=json.dumps(data))
    if reg.status_code == 200:
        logger.info(f'code: 20000, data: 增加成功！{instance}')
        return {"code": 20000, "data": "增加成功！"}
    else:
        logger.info(f'code: 50000, data: {reg.status_code}:{reg.text},{instance}')
        return {"code": 50000, "data": f'{reg.status_code}:{reg.text}'}


def _normalize_cell(value, idx, no_clean):
    """把单元格的值转成字符串，规则与原来（xlrd 1.2 时代）保持一致：

    - 数字：整数化后转字符串（9100.0 -> "9100"，2.5 -> "2.5"）
    - 空单元格："_"
    - 字符串：先去掉首尾空白，再按规则把特殊字符替换成下划线（no_clean 里的列不清洗）
    """
    # openpyxl 的类型比 xlrd 丰富，先统一成 xlrd 时代的形态：
    # 布尔值在 Excel 里本质是数字（TRUE=1 / FALSE=0）；日期是带小数的时间序列数
    if isinstance(value, bool):
        value = int(value)
    elif isinstance(value, (datetime.date, datetime.datetime)):
        value = excel_serial(value)
    if value is None:
        value = ''
    if isinstance(value, (int, float)):
        return str(int(value)) if value % 1 == 0 else str(value)
    text = str(value).strip()
    if text == '':
        return '_'
    if idx not in no_clean:
        text = _CLEAN_PATTERN.sub('_', text)
    return text


def excel_serial(value):
    """把 openpyxl 读出的日期换算成 Excel 的序列数（与 xlrd 读同一单元格得到的数值一致）。"""
    if isinstance(value, datetime.datetime):
        delta = value - datetime.datetime(1899, 12, 30)
        return delta.days + delta.seconds / 86400
    delta = value - datetime.date(1899, 12, 30)
    return float(delta.days)


def read_execl(file_contents, imptype):
    """读取 .xlsx 文件（第一个工作表），第一行为表头，其余每行导入为一条监控目标。"""
    try:
        # 调用方传入的是文件字节。openpyxl 收到 bytes 会按扩展名猜格式而误判，必须包成文件对象。
        data = openpyxl.load_workbook(BytesIO(file_contents), read_only=True, data_only=True)
    except Exception as e:
        logger.error(f"【import】无法读取导入文件,{e}\n{traceback.format_exc()}")
        return {"code": 50000, "data": "无法读取文件，请使用导入模板保存为 .xlsx 格式！"}
    table = data.worksheets[0]
    no_clean = _no_clean_columns(imptype)
    logger.info("【import】开始读取导入文件")
    count = 0
    for rownum, row in enumerate(table.iter_rows(values_only=True)):
        if rownum == 0:
            continue
        nrow = [_normalize_cell(cell, idx, no_clean) for idx, cell in enumerate(row)]
        imp = importconsul(nrow, imptype)
        count += 1
        if imp['code'] == 50000:
            data.close()
            return imp
    data.close()
    return {"code": 20000, "data": f"导入成功！共导入 {count} 条数据。"}


def read_csv(file_content, imptype):
    file_content_str = file_content.decode('utf-8')
    # 使用StringIO创建一个模拟的文件对象
    csvfile = StringIO(file_content_str)
    # 初始化一个空列表来存储处理后的数据
    processed_rows = []

    # 使用csv模块读取CSV文件
    reader = csv.reader(csvfile)
    next(reader)  # 跳过表头行

    # 遍历CSV文件的每一行
    for row in reader:
        nrow = []  # 初始化一个空列表来存储当前行的处理结果
        no_clean = _no_clean_columns(imptype)

        # 遍历当前行的每个单元格
        for idx, cell in enumerate(row):
            cell = cell.strip()  # 去除字符串两端的空白字符

            # 尝试将单元格内容转换为数字
            try:
                # 尝试转换为浮点数，然后检查是否为整数
                num = float(cell)
                if num.is_integer():
                    num = int(num)
                nrow.append(str(num))  # 将数字转换为字符串并添加到列表中
            except ValueError:
                # 如果转换失败，则执行字符串清洗操作
                if cell:  # 如果字符串非空
                    # 替换特殊字符为下划线，除了第6个单元格（索引为5）外
                    if idx not in no_clean:
                        cell = _CLEAN_PATTERN.sub('_', cell)
                else:
                    cell = '_'  # 空字符串替换为下划线
                nrow.append(cell)  # 将清洗后的字符串添加到列表中

        # 处理完当前行后，将其添加到processed_rows列表中
        processed_rows.append(nrow)

        imp = importconsul(nrow, imptype)
        if imp['code'] == 50000:
            return imp

    # 返回处理后的数据或其他信息，例如成功消息和处理的行数
    return {"code": 20000, "data": f"处理成功！共处理 {len(processed_rows)} 条数据。", "rows": processed_rows}
