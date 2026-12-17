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
    def test_arm64_dockerfile_matches_main(self):
        """Dockerfile-arm64 的构建步骤必须与主 Dockerfile 一致，只有 BASE_IMAGE 默认值可以不同。

        这个文件之前因为长期没人同步，一直停在 python:3.10，用它构建出来的镜像跑不了新代码。
        """
        main = dockerfile_steps(os.path.join(BASE_DIR, 'Dockerfile'))
        arm64 = dockerfile_steps(os.path.join(BASE_DIR, 'Dockerfile-arm64'))
        self.assertEqual(len(main), len(arm64), '两份 Dockerfile 的指令数量应相同')
        for index, (a, b) in enumerate(zip(main, arm64)):
            if a.startswith('ARG BASE_IMAGE=') and b.startswith('ARG BASE_IMAGE='):
                continue
            self.assertEqual(a, b, f'第 {index + 1} 条指令不一致')

    def test_uses_glibc_base_image(self):
        """基础镜像必须是 glibc 版本：pymongo 没有 musl wheel，alpine 上无法以 wheel 安装。"""
        for name in ('Dockerfile', 'Dockerfile-arm64'):
            with self.subTest(dockerfile=name):
                text = read(os.path.join(BASE_DIR, name))
                for line in text.splitlines():
                    if line.strip().startswith(('FROM', 'ARG BASE_IMAGE')):
                        self.assertNotRegex(line.lower(), r'alpine',
                                            f'{name} 不能使用 alpine 基础镜像：{line.strip()}')

    def test_python_version_matches_site_packages_path(self):
        """COPY 的 site-packages 路径里的 Python 版本要与基础镜像一致。"""
        for name in ('Dockerfile', 'Dockerfile-arm64'):
            with self.subTest(dockerfile=name):
                text = read(os.path.join(BASE_DIR, name))
                base = re.search(r'ARG BASE_IMAGE=\S*python:(\d+)\.(\d+)', text)
                self.assertIsNotNone(base, f'{name} 的 BASE_IMAGE 应写明 Python 主次版本')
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
    def test_arm64_dockerfile_matches_main(self):
        frontend = os.path.join(ROOT_DIR, 'vue-consul')
        main = dockerfile_steps(os.path.join(frontend, 'Dockerfile'))
        arm64 = dockerfile_steps(os.path.join(frontend, 'Dockerfile-arm64'))
        self.assertEqual(main, arm64, '前端两份 Dockerfile 的构建步骤应完全相同')

    def test_no_legacy_openssl_flag(self):
        """Node 26 不再需要 --openssl-legacy-provider。"""
        frontend = os.path.join(ROOT_DIR, 'vue-consul')
        for name in ('Dockerfile', 'Dockerfile-arm64'):
            steps = dockerfile_steps(os.path.join(frontend, name))
            # 只检查有效指令（注释里提到这个词是正常的）
            self.assertFalse(any('openssl-legacy-provider' in step for step in steps),
                             f'{name} 的指令里仍有 --openssl-legacy-provider')
            self.assertTrue(any('npm run build' in step for step in steps), f'{name} 应执行 npm run build')


class InstallScriptTest(unittest.TestCase):
    """安装脚本生成的部署配置要能配合当前版本工作。"""

    SCRIPTS = {
        'all': os.path.join(ROOT_DIR, 'install', 'docker-compose', 'all_install.sh'),
        'tensuns_only': os.path.join(ROOT_DIR, 'install', 'docker-compose', 'tensuns_install_only.sh'),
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
