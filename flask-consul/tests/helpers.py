"""后端单元测试的公共辅助：在打桩的环境里加载项目模块。

units / views 下的模块大多在导入时就读取 config、访问 Consul，所以测试必须先替换这些依赖再导入。

注意一个容易踩的坑：仅把桩放进 sys.modules['units.consul_kv'] 并不够。
别的模块执行 `from units import consul_kv` 时，Python 的导入系统会先看 `units` 包对象上
有没有 consul_kv 属性，没有就重新导入真实模块，把桩覆盖掉。
所以这里同时把桩绑定到包对象的属性上，并在使用后恢复原状。
"""
import importlib
import sys
import types
from unittest import mock


def stub_modules(stubs):
    """把 stubs（{完整模块名: 模块对象或桩}）安装到 sys.modules，并绑定到各自的父包上。

    返回恢复函数；调用后 sys.modules 与父包属性都还原成安装之前的样子。
    """
    # 父包必须先存在，才能把桩绑定到它的属性上（units 是命名空间包，可能还没被导入过）。
    # 按「浅的先装」的顺序处理，保证安装子模块桩时父包已经就位。
    ordered = sorted(stubs, key=lambda name: name.count('.'))
    touched_parents = set()
    for name in ordered:
        parent_name, _, _ = name.rpartition('.')
        if parent_name and parent_name not in sys.modules:
            importlib.import_module(parent_name)
            touched_parents.add(parent_name)

    saved_modules = {name: sys.modules.get(name) for name in ordered}
    saved_parents = {name: sys.modules.get(name) for name in touched_parents}
    saved_attrs = {}
    for name in ordered:
        sys.modules[name] = stubs[name]
        parent_name, _, child = name.rpartition('.')
        if parent_name:
            parent = sys.modules.get(parent_name)
            if parent is not None:
                saved_attrs[name] = getattr(parent, child, None)
                # 同时绑定到父包属性上：`from units import x`、`from units.prom import x`
                # 这类语句会先取父包的属性，只放在 sys.modules 里会被真实模块覆盖
                setattr(parent, child, stubs[name])

    def restore():
        for name, original in saved_modules.items():
            if original is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = original
        for name, value in saved_attrs.items():
            parent_name, _, child = name.rpartition('.')
            parent = sys.modules.get(parent_name)
            if parent is not None:
                if value is None:
                    if hasattr(parent, child):
                        delattr(parent, child)
                else:
                    setattr(parent, child, value)
        # 本次调用为了让父包就位而额外导入的包，恢复时移除
        for name in touched_parents:
            if saved_parents[name] is None:
                sys.modules.pop(name, None)

    return restore


def _is_project_module(name):
    """项目自己的模块（被测代码及其依赖）。测试结束后要把它们从 sys.modules 里清掉。"""
    root = name.partition('.')[0]
    return root in ('units', 'views', 'config', 'myaes', 'manager')


def load_module(module_name, *, secret=None, config=None, consul=None, extra_stubs=None):
    """在打桩的环境里导入项目的某个模块，返回 (导入的模块, 恢复函数)。

    :param module_name: 例如 'units.token_auth' 或 'views.prom.cloud_metrics'
    :param secret: consul_kv.get_value('.../skey') 返回的内容；为 None 时一律返回空 dict
    :param config: 自定义的 config 桩（需要额外的配置项时使用）
    :param consul: 自定义的 consul_kv 桩
    :param extra_stubs: {完整模块名: 桩}，被测模块还依赖的其它模块
                        （例如 units.token_auth、units.prom 及其子模块）

    这是唯一负责安装/恢复桩的地方：不要在调用方再叠加一层 sys.modules 的替换，
    嵌套的两层各自恢复会互相干扰，造成依赖执行顺序的偶现失败。

    恢复函数会做两件事：
    1. 把加载期间新进入 sys.modules 的项目模块移除（包括被测模块本身），
       避免它带着桩环境里的对象被后面的测试复用；
    2. 把所有被替换的依赖还原成加载之前的样子。
    """
    fake_config = config or types.SimpleNamespace(
        consul_token='t', consul_url='http://consul:8500/v1', consul_kv_cache_ttl=5)
    fake_log = types.SimpleNamespace(logger=mock.MagicMock())
    fake_kv = consul or types.ModuleType('units.consul_kv')
    if consul is None:
        fake_kv.get_value = lambda path: dict(secret) if secret else {}

    stubs = {
        'config': fake_config,
        'units.config_log': fake_log,
        'units.consul_kv': fake_kv,
        'myaes': types.ModuleType('myaes'),
    }
    stubs.update(extra_stubs or {})

    before = set(sys.modules)
    before.update(stubs)
    restore_stubs = stub_modules(stubs)
    sys.modules.pop(module_name, None)
    try:
        module = importlib.import_module(module_name)
    except BaseException:
        restore_stubs()
        raise

    def restore_all():
        # 1) 移除加载期间新进来的项目模块（保留新进来的第三方库，避免重复导入的开销与副作用）
        for name in [n for n in sys.modules if n not in before and _is_project_module(n)]:
            sys.modules.pop(name, None)
        # 2) 还原被替换的依赖
        restore_stubs()

    return module, restore_all


# 兼容旧名字
load_unit = load_module


class _Anything(types.ModuleType):
    """「什么都有」的包桩：任意属性、任意子模块都存在。

    用于让 `from some_sdk import Whatever`、`from some_sdk.sub.deeper import *`、
    `import some_sdk.sub.module` 这类导入语句成功。拿到的对象可以被调用、可以当基类、可以继续取属性。
    测试里真正会用到的名字，之后会被显式替换成有意义的桩。
    """

    def __init__(self, name):
        super().__init__(name)
        self.__path__ = []          # 让它被当作包，子模块可以解析
        self.__all__ = []           # `from x import *` 时不导出任何名字（被测模块用到的名字另行显式提供）

    def __getattr__(self, name):
        if name.startswith('__') and name.endswith('__'):
            raise AttributeError(name)
        if name.startswith('_'):
            raise AttributeError(name)
        return _make_placeholder(f'{self.__name__}.{name}')


def _make_placeholder(name):
    def __getattr__(cls, item):
        if item.startswith('__') and item.endswith('__'):
            raise AttributeError(item)
        return _make_placeholder(f'{name}.{item}')

    def __call__(self, *args, **kwargs):
        return _make_placeholder(f'{name}()')

    Placeholder = type(name.rsplit('.', 1)[-1], (object,), {
        '__module__': name, '__qualname__': name, '__getattr__': __getattr__, '__call__': __call__,
    })
    return Placeholder


def sdk_stubs(package_names):
    """为一组第三方 SDK 的顶层包生成桩：{包名: _Anything 包}，并为每个桩注册一个导入查找器，
    使它的任意子模块（如 huaweicloudsdkcore.auth.credentials）都能被导入。

    用于被测模块在顶层 import 了一堆云厂商 SDK、而测试并不会真正调用它们的场景。
    返回 (桩字典, 恢复函数)；恢复函数会注销导入查找器并清理它创建的子模块。
    """
    stubs = {name: _Anything(name) for name in package_names}

    class _Finder:
        """把 `顶层桩包.任意.子模块` 解析成 _Anything 子包。"""

        def find_spec(self, fullname, path=None, target=None):
            root = fullname.partition('.')[0]
            if root not in stubs or '.' not in fullname:
                return None
            import importlib.util
            spec = importlib.util.spec_from_loader(fullname, self, is_package=True)
            return spec

        def create_module(self, spec):
            return _Anything(spec.name)

        def exec_module(self, module):
            pass

    finder = _Finder()
    created = []
    sys.meta_path.insert(0, finder)

    def restore():
        if finder in sys.meta_path:
            sys.meta_path.remove(finder)
        for name in [n for n in sys.modules if isinstance(sys.modules[n], _Anything)]:
            sys.modules.pop(name, None)

    return stubs, restore


CLOUD_SDK_PACKAGES = (
    'Tea',
    'alibabacloud_tea_util', 'alibabacloud_tea_openapi', 'alibabacloud_tea',
    'alibabacloud_ecs20140526', 'alibabacloud_rds20140815', 'alibabacloud_r_kvstore20150101',
    'alibabacloud_resourcemanager20200331', 'alibabacloud_swas_open20200601',
    'alibabacloud_elasticsearch20170613', 'alibabacloud_alikafka20190916',
    'alibabacloud_bssopenapi20171214',
    'huaweicloudsdkcore', 'huaweicloudsdkecs', 'huaweicloudsdkeps', 'huaweicloudsdkbss',
    'huaweicloudsdkrds', 'huaweicloudsdkces', 'huaweicloudsdkdcs', 'huaweicloudsdkkafka',
    'huaweicloudsdkcss',
    'aliyunsdkcore', 'aliyunsdkcms', 'tencentcloud', 'azure', 'boto3', 'botocore',
)
