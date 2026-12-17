#!/usr/bin/env python3
"""生成 tests/unit/pages-smoke.spec.js：把路由里的每个页面都挂载一次的冒烟测试。

用法（在 vue-consul 目录下）：
    python tools/gen-pages-smoke.py

什么时候需要重新运行：
- 在路由里新增了页面
- 在 src/api 下新增了模块或导出函数

页面清单取自 src/router/index.js，api 模块的导出清单取自 src/api/*.js。
测试的其余内容在 tools/pages-smoke.template.js 里，本脚本只负责把这两份清单填进去。
"""
import glob
import io
import os
import re

VUE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(VUE_DIR, 'src')
TEMPLATE = os.path.join(VUE_DIR, 'tools', 'pages-smoke.template.js')
OUTPUT = os.path.join(VUE_DIR, 'tests', 'unit', 'pages-smoke.spec.js')


def read(path):
    with io.open(path, encoding='utf-8') as handle:
        return handle.read()


def main():
    router = read(os.path.join(SRC, 'router', 'index.js'))
    pages = sorted(set(re.findall(r"import\('(@/views/[^']+)'\)", router)))

    # 每个 api 模块实际导出的函数
    apis = {}
    for path in sorted(glob.glob(os.path.join(SRC, 'api', '*.js'))):
        name = os.path.splitext(os.path.basename(path))[0]
        functions = re.findall(r'export function (\w+)', read(path))
        if functions:
            apis[name] = functions

    def identifier(path):
        return 'Page_' + re.sub(r'[^A-Za-z0-9]+', '_', path.replace('@/views/', '')).strip('_')

    api_mocks = '\n'.join(
        "vi.mock('@/api/%s', () => ({ %s }))" % (name, ', '.join('%s: universal' % f for f in functions))
        for name, functions in apis.items())
    page_imports = '\n'.join("import %s from '%s'" % (identifier(p), p) for p in pages)
    page_table = '\n'.join("  '%s': %s," % (p.replace('@/views/', ''), identifier(p)) for p in pages)
    # 与 vi.mock 里的写法保持一致：每个导出函数都指向 universal。
    # 键名要加引号：有的模块名含连字符（node-exporter、user-ops），不加引号不是合法的标识符
    api_stubs = ',\n'.join("      '%s': { %s }" % (name, ', '.join('%s: 1' % f for f in functions))
                           for name, functions in apis.items())
    api_loaders = ',\n'.join("      '%s': () => import('@/api/%s')" % (name, name) for name in apis)

    text = read(TEMPLATE)
    for marker, value in (('/*__API_MOCKS__*/', api_mocks), ('/*__PAGE_IMPORTS__*/', page_imports),
                          ('/*__PAGE_TABLE__*/', page_table), ('/*__API_LOADERS__*/', api_loaders),
                          ('/*__API_STUBS__*/', api_stubs)):
        if marker not in text:
            raise SystemExit('模板里找不到占位符: ' + marker)
        text = text.replace(marker, value)
    leftover = re.findall(r'/\*__[A-Z_]+__\*/', text)
    if leftover:
        raise SystemExit('模板里还有未替换的占位符: %s' % leftover)

    with io.open(OUTPUT, 'w', encoding='utf-8', newline='\n') as handle:
        handle.write(text)
    print('已生成 %s' % os.path.relpath(OUTPUT, VUE_DIR))
    print('  页面 %d 个，api 模块 %d 个，导出函数 %d 个' % (
        len(pages), len(apis), sum(len(f) for f in apis.values())))


if __name__ == '__main__':
    main()
