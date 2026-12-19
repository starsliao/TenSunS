"""部署相关文件的检查：Dockerfile、依赖清单、安装脚本之间保持一致。

这些检查不需要构建镜像，在没有 docker 的开发机上也能运行。
"""
import io
import os
import re
import subprocess
import sys
import unittest

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT_DIR = os.path.dirname(BASE_DIR)


def read(path):
    with io.open(path, encoding='utf-8') as f:
        return f.read()


def dockerfile_steps(path):
    """取出 Dockerfile 的有效指令（去掉注释与空行），用于比较两份文件的构建步骤。"""
    lines = []
    for line in read(path).splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith('#'):
            lines.append(stripped)
    return lines


class DockerfileTest(unittest.TestCase):
    def test_uses_glibc_base_image(self):
        """基础镜像必须是 glibc 版本：pymongo 没有 musl wheel，alpine 上无法以 wheel 安装。"""
        text = read(os.path.join(BASE_DIR, 'Dockerfile'))
        for line in text.splitlines():
            if line.strip().startswith(('FROM', 'ARG BASE_IMAGE')):
                self.assertNotRegex(line.lower(), r'alpine',
                                    f'Dockerfile 不能使用 alpine 基础镜像：{line.strip()}')

    def test_python_version_matches_site_packages_path(self):
        """COPY 的 site-packages 路径里的 Python 版本要与基础镜像一致。"""
        text = read(os.path.join(BASE_DIR, 'Dockerfile'))
        base = re.search(r'ARG BASE_IMAGE=\S*python:(\d+)\.(\d+)', text)
        self.assertIsNotNone(base, 'Dockerfile 的 BASE_IMAGE 应写明 Python 主次版本')
        expected = f'/usr/local/lib/python{base.group(1)}.{base.group(2)}/site-packages'
        self.assertIn(f'COPY --from=builder {expected} {expected}', text,
                      'site-packages 的路径应与基础镜像的 Python 版本一致')

    def test_requirements_are_pinned_and_complete(self):
        """requirements.txt：每行都锁定精确版本，且能解析出所有顶层依赖。"""
        text = read(os.path.join(BASE_DIR, 'requirements.txt'))
        entries = [line.strip() for line in text.splitlines()
                   if line.strip() and not line.strip().startswith('#')]
        self.assertGreater(len(entries), 50)
        for entry in entries:
            self.assertRegex(entry, r'^[A-Za-z0-9_.\-]+==[0-9][A-Za-z0-9_.+]*$',
                             f'依赖必须用 == 锁定精确版本：{entry}')

    def test_code_imports_are_declared(self):
        """代码里 import 的第三方包都要在 requirements.txt 里声明。"""
        declared = set()
        for entry in read(os.path.join(BASE_DIR, 'requirements.txt')).splitlines():
            entry = entry.strip()
            if entry and not entry.startswith('#'):
                declared.add(re.split('[=<>!~]', entry)[0].lower().replace('_', '-'))
        # import 名与包名不一致的情况。判断「是否已声明」时，只要 requirements 里
        # 有任意一个包提供该导入名就算已声明（云厂商 SDK 会被拆成很多个子包）
        namespace_to_packages = {
            'Tea': ('alibabacloud-tea', 'darabonba-core'),
            'aliyunsdkcore': ('aliyun-python-sdk-core',),
            'aliyunsdkcms': ('aliyun-python-sdk-cms',),
            'tencentcloud': ('tencentcloud-sdk-python-',),
            'azure': ('azure-',),
            'huaweicloudsdkcore': ('huaweicloudsdkcore',),
        }
        # 标准库
        stdlib = set(sys.stdlib_module_names)
        third_party = set()
        for root, dirs, files in os.walk(BASE_DIR):
            dirs[:] = [d for d in dirs if d not in ('__pycache__', 'tests', '.git')]
            for name in files:
                if not name.endswith('.py'):
                    continue
                try:
                    import ast
                    with io.open(os.path.join(root, name), encoding='utf-8') as f:
                        tree = ast.parse(f.read())
                except SyntaxError:
                    continue
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        for alias in node.names:
                            third_party.add(alias.name.split('.')[0])
                    elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                        third_party.add(node.module.split('.')[0])
        # 导入名与包名一对一不一致的情况
        import_to_package = {
            'Crypto': 'pycryptodome', 'bs4': 'beautifulsoup4',
            'dateutil': 'python-dateutil', 'yaml': 'pyyaml', 'dotenv': 'python-dotenv',
        }
        local = {'units', 'views', 'config', 'manager', 'wsgi', 'myaes', 'tests', 'helpers',
                 'tools', 'consul_kv', 'consul_svc', 'consul_manager'}   # 通过 sys.path 导入的项目内模块

        def is_declared(mod):
            name = import_to_package.get(mod, mod.lower().replace('_', '-'))
            if name in declared:
                return True
            for prefix in namespace_to_packages.get(mod, ()):
                if any(pkg == prefix.rstrip('-') or pkg.startswith(prefix) for pkg in declared):
                    return True
            return False

        missing = sorted(mod for mod in third_party if mod not in stdlib and mod not in local and not is_declared(mod))
        self.assertEqual(missing, [], '代码里 import 了但 requirements.txt 没有声明的包')


class FrontendDockerfileTest(unittest.TestCase):
    def test_no_legacy_openssl_flag(self):
        """Node 26 不再需要 --openssl-legacy-provider。"""
        frontend = os.path.join(ROOT_DIR, 'vue-consul')
        steps = dockerfile_steps(os.path.join(frontend, 'Dockerfile'))
        # 只检查有效指令（注释里提到这个词是正常的）
        self.assertFalse(any('openssl-legacy-provider' in step for step in steps),
                         'Dockerfile 的指令里仍有 --openssl-legacy-provider')
        self.assertTrue(any('npm run build' in step for step in steps), 'Dockerfile 应执行 npm run build')


class DockerfileInventoryTest(unittest.TestCase):
    def test_only_two_dockerfiles(self):
        """仓库里只保留 flask-consul/Dockerfile 与 vue-consul/Dockerfile。

        曾经有过几个变体（tensuns 定制版、阿里云备份版、两个 arm64 版），都因为长期没人同步而失效：
        有的依赖仓库里根本不存在的文件，有的停在旧版本的基础镜像上，构建出来的镜像跑不了新代码。
        需要换基础镜像时用主 Dockerfile 的 BASE_IMAGE 构建参数，不要再新增变体。
        """
        found = []
        for root, dirs, files in os.walk(ROOT_DIR):
            dirs[:] = [d for d in dirs if d not in ('.git', 'node_modules', 'dist', '.codegraph', '__pycache__')]
            for name in files:
                # 变体的命名不统一：有点号（Dockerfile.bak_aliyun）也有连字符（Dockerfile-arm64），
                # 所以凡是名字以 Dockerfile 开头的文件都算
                if name == 'Dockerfile' or name.startswith('Dockerfile'):
                    found.append(os.path.relpath(os.path.join(root, name), ROOT_DIR).replace(os.sep, '/'))
        self.assertEqual(sorted(found), ['flask-consul/Dockerfile', 'vue-consul/Dockerfile'])

    def test_no_arm_mentions_in_build_files(self):
        """构建与部署相关文件里不应再出现 arm64 / aarch64。"""
        targets = [os.path.join(ROOT_DIR, 'Makefile'),
                   os.path.join(BASE_DIR, 'Dockerfile'),
                   os.path.join(ROOT_DIR, 'vue-consul', 'Dockerfile'),
                   os.path.join(ROOT_DIR, 'README.md')]
        targets += [os.path.join(dp, f) for dp, _, fs in os.walk(os.path.join(ROOT_DIR, 'install-old')) for f in fs]
        for path in targets:
            if not os.path.exists(path):
                continue
            with open(path, encoding='utf-8', errors='replace') as handle:
                text = handle.read()
            self.assertNotRegex(text.lower(), r'arm64|aarch64',
                                f'{os.path.relpath(path, ROOT_DIR)} 里仍有 arm64 / aarch64 的内容')


class InstallScriptTest(unittest.TestCase):
    """旧版安装脚本（install-old/，v1.2.1 及更早版本使用）生成的部署配置要能配合当前版本工作。

    install 目录已改名为 install-old：当前的安装方式是仓库根目录的 docker-compose.yml（从源码构建）。
    旧脚本仍留在仓库里给还在用旧版本的用户，所以这里继续检查它们。
    """

    SCRIPTS = {
        'all': os.path.join(ROOT_DIR, 'install-old', 'docker-compose', 'all_install.sh'),
        'tensuns_only': os.path.join(ROOT_DIR, 'install-old', 'docker-compose', 'tensuns_install_only.sh'),
    }

    def test_required_env_present(self):
        """flask-consul 的三个必填环境变量在安装脚本里都要出现，否则容器启动即失败。"""
        required = ('consul_token', 'consul_url', 'admin_passwd')
        for label, path in self.SCRIPTS.items():
            with self.subTest(script=label):
                text = read(path)
                for key in required:
                    self.assertIn(f'{key}:', text, f'{os.path.basename(path)} 里缺少环境变量 {key}')

    def test_consul_url_keeps_v1_suffix(self):
        for label, path in self.SCRIPTS.items():
            with self.subTest(script=label):
                self.assertRegex(read(path), r'consul_url:\s*\S+/v1\b')

    def test_compose_version_key_is_obsolete(self):
        """docker compose v2 已废弃 version 字段（会打印警告）；这里只做提示，不断言。"""
        for label, path in self.SCRIPTS.items():
            if re.search(r'^version:\s', read(path), re.M):
                print(f'\n提示：{os.path.basename(path)} 里的 version 字段在 docker compose v2 中已废弃')


if __name__ == '__main__':
    unittest.main()
