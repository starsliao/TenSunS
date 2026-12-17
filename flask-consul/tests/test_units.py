"""导入功能的单元测试。

重点验证：Excel 导入从 xlrd 1.2 迁移到 openpyxl 后，
每行数据清洗的结果与迁移前完全一致。
"""
import datetime
import io
import os
import re
import sys
import unittest
from unittest import mock

import openpyxl

# 让测试可以 import 项目根目录下的 units 包
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from helpers import load_module  # noqa: E402


def build_xlsx(rows):
    wb = openpyxl.Workbook()
    ws = wb.active
    for row in rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# 迁移前的清洗正则（与 units/upload.py 里的 _CLEAN_PATTERN 匹配同一字符集）
LEGACY_PATTERN = re.compile(r'[[ \]`~!\\#$^/&*=|"{}\':;?\t\n]')


def legacy_normalize(value, idx, no_clean):
    """迁移前（xlrd 1.2）的单元格清洗逻辑，行为照搬，作为参照。

    迁移前的原始写法是一个普通字符串正则，里面的右方括号用了无效转义，开头的两个
    左方括号还会触发「嵌套集合」的 FutureWarning。这里改用等价的 raw 字符串书写，
    正则语义与原来完全相同，但不会在未来的 Python 版本里变成语法错误。
    """
    try:
        float(value)
        if value % 1 == 0:
            value = int(value)
        return str(value)
    except Exception:
        j = value.strip()
        j = '_' if j == '' else j
        if idx not in no_clean:
            j = LEGACY_PATTERN.sub('_', j)
        return j


def legacy_rows(xlsx_bytes):
    """迁移前的读取方式：xlrd 1.2 读出每行再做清洗。"""
    import xlrd
    data = xlrd.open_workbook(file_contents=xlsx_bytes, encoding_override='utf-8')
    table = data.sheets()[0]
    out = []
    for rownum in range(table.nrows):
        row = table.row_values(rownum)
        if rownum == 0:
            continue
        out.append([legacy_normalize(cell, idx, [5]) for idx, cell in enumerate(row)])
    return out


ROWS = [
    ['机房/公司', '租户/部门', '区域/项目', '分组/环境', '名称', '实例(IP:端口)', '系统(linux/windows)'],
    ['阿里云', '财务部', '华东1', '生产', 'web-01', '10.0.0.1:9100', 'linux'],
    ['腾讯云', '测试部', None, 'dev', 'db', '10.0.0.2:3306', 'windows'],
    ['华为云', '运维部', '华南', 'prod', 'cache', '10.0.0.3:6379', None],
    ['  带空格  ', 'a b', 'x:y', 'p/q', 'q r', '10.0.0.4:9100', 'linux'],
    ['.aws', 'y'],
    [100, 2.5, 'a b', 'x:y', 'p/q', '1.2.3.4:80', True],
]


class ExcelImportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.upload, restore = load_module('units.upload')
        cls.addClassCleanup(restore)
        cls.xlsx = build_xlsx(ROWS)

    def test_rows_match_legacy_xlrd(self):
        """openpyxl 实现读出的每一行，都与迁移前 xlrd 1.2 的结果完全一致。"""
        upload = self.upload
        captured = []

        def fake_register(row, imptype):
            captured.append(list(row))
            return {'code': 20000}

        with mock.patch.object(upload, 'importconsul', side_effect=fake_register):
            result = upload.read_execl(self.xlsx, 'selfnode')
        self.assertEqual(result['code'], 20000)
        self.assertEqual(captured, legacy_rows(self.xlsx))


class NormalizeCellTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.upload, restore = load_module('units.upload')
        cls.addClassCleanup(restore)

    def test_values(self):
        norm = self.upload._normalize_cell
        no_clean = [5]
        self.assertEqual(norm('阿里云', 0, no_clean), '阿里云')
        self.assertEqual(norm(' a b ', 1, no_clean), 'a_b')
        self.assertEqual(norm(9100.0, 5, no_clean), '9100')
        self.assertEqual(norm(9100, 5, no_clean), '9100')
        self.assertEqual(norm(2.5, 5, no_clean), '2.5')
        self.assertEqual(norm(None, 2, no_clean), '_')
        self.assertEqual(norm('', 2, no_clean), '_')
        self.assertEqual(norm('  ', 2, no_clean), '_')
        # 索引 5（实例地址）不清洗
        self.assertEqual(norm('10.0.0.1:9100', 5, no_clean), '10.0.0.1:9100')
        self.assertEqual(norm('x:y', 2, no_clean), 'x_y')
        # 布尔值：Excel 里 TRUE 是数字 1
        self.assertEqual(norm(True, 6, no_clean), '1')
        self.assertEqual(norm(False, 6, no_clean), '0')
        # 日期：Excel 内部是序列数（参照值来自 xlrd 1.2 读取同一单元格的结果）
        self.assertEqual(norm(datetime.datetime(2026, 12, 18), 0, no_clean), '46374')
        self.assertEqual(norm(datetime.datetime(2026, 12, 18, 6, 0, 0), 0, no_clean), '46374.25')
        self.assertEqual(norm(datetime.date(2026, 1, 1), 0, no_clean), '46023')

    def test_kafka_keeps_exporter_column(self):
        """Kafka/ES 导入时第 8 列（Exporter 地址）不清洗。"""
        norm = self.upload._normalize_cell
        no_clean = self.upload._no_clean_columns('selfkafka')
        self.assertEqual(no_clean, [5, 7])
        self.assertEqual(norm('10.0.0.26:9308', 7, no_clean), '10.0.0.26:9308')
        self.assertEqual(norm('10.0.0.26:9308', 7, self.upload._no_clean_columns('selfnode')), '10.0.0.26_9308')


class TokenAuthTest(unittest.TestCase):
    """登录 token：从已移除的 TimedJSONWebSignatureSerializer 换成 URLSafeTimedSerializer。"""

    @classmethod
    def setUpClass(cls):
        cls.token_auth, restore = load_module(
            'units.token_auth', secret={'sk': 'test-secret-key-for-unit-tests'})
        cls.addClassCleanup(restore)

    def test_roundtrip(self):
        token = self.token_auth.generate_token('admin')
        self.assertTrue(self.token_auth.verify_token(token))

    def test_payload_has_no_password(self):
        """载荷里只有用户名和签发时间，不再包含 admin 密码。"""
        payload = self.token_auth.s.loads(self.token_auth.generate_token('admin'))
        self.assertEqual(set(payload), {'username', 'iat'})
        self.assertEqual(payload['username'], 'admin')

    def test_tampered(self):
        token = self.token_auth.generate_token('admin')
        self.assertFalse(self.token_auth.verify_token(token[:-3] + 'abc'))

    def test_expired(self):
        token = self.token_auth.generate_token('admin')
        with mock.patch.object(self.token_auth, 'TOKEN_MAX_AGE', -1):
            self.assertFalse(self.token_auth.verify_token(token))

    def test_empty(self):
        self.assertFalse(self.token_auth.verify_token(''))
        self.assertFalse(self.token_auth.verify_token(None))


if __name__ == '__main__':
    unittest.main()
