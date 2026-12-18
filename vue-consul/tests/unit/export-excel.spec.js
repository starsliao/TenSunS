/**
 * 导出 Excel 的测试。
 *
 * 其它测试都把 @/vendor/Export2Excel 整个 mock 掉，只能验证「调用方传了什么参数」；
 * 这里不 mock 它，真实生成 xlsx，再解压校验内部的工作表 XML：列宽、默认字体、合并区域、单元格内容。
 */
import { unzipSync, strFromU8 } from 'fflate'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'

const saved = []

// file-saver 的实现是 `var saveAs = window.saveAs || (默认的下载逻辑)`：
// 页面上已有 saveAs 时它会直接使用。借这一点捕获下载动作，不必去 mock 这个 UMD 包
// （在 vitest 里 vi.mock('file-saver') 不会生效）。
beforeEach(() => {
  saved.length = 0
  window.saveAs = (blob, filename) => saved.push({ blob, filename })
})
afterEach(() => {
  delete window.saveAs
})

// 用 fflate 解压 xlsx（本质是个 zip），得到 { 路径: 文本 }
const unzip = async blob => {
  const bytes = new Uint8Array(await blob.arrayBuffer())
  return Object.fromEntries(
    Object.entries(unzipSync(bytes)).map(([name, data]) => [name, strFromU8(data)])
  )
}

// 从 sharedStrings.xml 里取出所有字符串（还原 XML 实体），顺序即编号
const decode = text =>
  text.replace(/&(lt|gt|amp|quot|apos);/g, (_, name) => ({ lt: '<', gt: '>', amp: '&', quot: '"', apos: "'" })[name])
const sharedStrings = xml => [...xml.matchAll(/<si><t(?: [^>]*)?>([\s\S]*?)<\/t><\/si>/g)].map(m => decode(m[1]))
const cellsOf = (sheetXml, strings) =>
  Object.fromEntries(
    [...sheetXml.matchAll(/<c r="([A-Z]+\d+)"([^>]*)>(?:<v>([^<]*)<\/v>)?<\/c>/g)].map(m => {
      const isShared = /\bt="s"/.test(m[2])
      return [m[1], isShared ? strings[Number(m[3])] : m[3]]
    })
  )

// 与 blackbox 页面的导出参数一致
const HEADER = ['监控模块', '公司部门', '项目', '环境', '名称', 'URL(tcp的格式为IP:端口,URL需要以http(s)://开头)']
const DATA = [
  ['http', '技术部', '商城', 'prod', '首页', 'https://www.example.com/'],
  ['tcp', '运维部', 'TenSunS', 'test', 'mysql', '10.0.0.1:3306']
]

let excel
beforeEach(async () => {
  excel = await import('@/vendor/Export2Excel')
})

describe('export_json_to_excel', () => {
  it('按传入的文件名保存为 .xlsx，内容是一个可用的工作表', async () => {
    await excel.export_json_to_excel({ header: HEADER, data: DATA, filename: 'Blackbox-list' })
    expect(saved).toHaveLength(1)
    expect(saved[0].filename).toBe('Blackbox-list.xlsx')
    expect(saved[0].blob.size).toBeGreaterThan(0)

    const files = await unzip(saved[0].blob)
    const strings = sharedStrings(files['xl/sharedStrings.xml'])
    const cells = cellsOf(files['xl/worksheets/sheet1.xml'], strings)

    // 表头在第一行，数据依次在后
    expect(cells.A1).toBe('监控模块')
    expect(cells.F1).toBe(HEADER[5])
    expect(cells.A2).toBe('http')
    expect(cells.F3).toBe('10.0.0.1:3306')
    // 工作表名沿用原来的 SheetJS
    expect(files['xl/workbook.xml']).toContain('name="SheetJS"')
  })

  it('列宽与原实现（SheetJS）一致：按内容长度计算并加上相同的换算', async () => {
    // 第一列的内容：'监控模块'(4 个中文 => 8)、'http'(4)、'tcp'(3)，最宽 8 个字符
    await excel.export_json_to_excel({ header: HEADER, data: DATA, filename: 'w' })
    const { 'xl/worksheets/sheet1.xml': sheet } = await unzip(saved[0].blob)
    const widths = [...sheet.matchAll(/<col min="(\d+)" max="\d+" width="([\d.]+)" customWidth="1"\/>/g)].map(m => [
      Number(m[1]),
      Number(m[2])
    ])
    // SheetJS 的换算：round((字符数 * 6 + 5) / 6 * 256) / 256
    expect(widths[0]).toEqual([1, 8.83203125])
    expect(widths).toHaveLength(HEADER.length)
    // 第 6 列：表头 URL(tcp的格式为IP:端口,URL需要以http(s)://开头) 共 36 个字符
    expect(HEADER[5]).toHaveLength(36)
    expect(widths[5][1]).toBe(36.83203125)
  })

  it('默认字体与原实现一致：Calibri 12', async () => {
    await excel.export_json_to_excel({ header: HEADER, data: DATA, filename: 'w' })
    const { 'xl/styles.xml': styles } = await unzip(saved[0].blob)
    expect(styles).toContain('<sz val="12"/>')
    expect(styles).toContain('<name val="Calibri"/>')
  })

  it('数字写成数值、空值不写、以 = 开头的字符串按文本写入而不是公式', async () => {
    await excel.export_json_to_excel({
      header: ['端口', '备注', '公式样式的文本'],
      data: [[9100, null, '=1+1'], [3306, '', '=HYPERLINK("http://evil.example")']],
      filename: 'w'
    })
    const files = await unzip(saved[0].blob)
    const sheet = files['xl/worksheets/sheet1.xml']
    const strings = sharedStrings(files['xl/sharedStrings.xml'])
    const cells = cellsOf(sheet, strings)

    expect(cells.A2).toBe('9100')
    expect(cells.A3).toBe('3306')
    expect(cells.B2).toBeUndefined()
    expect(cells.C2).toBe('=1+1')
    expect(cells.C3).toBe('=HYPERLINK("http://evil.example")')
    // 整个工作表里没有公式节点
    expect(sheet).not.toContain('<f>')
  })

  it('XML 特殊字符被转义，读回后与输入一致', async () => {
    const text = 'A & B < C > D "引号"'
    await excel.export_json_to_excel({ header: ['x&y'], data: [[text]], filename: 'w' })
    const files = await unzip(saved[0].blob)
    const strings = sharedStrings(files['xl/sharedStrings.xml'])
    // sharedStrings.xml 是 XML 文本：特殊字符以实体形式存放，读回后与输入一致
    expect(files['xl/sharedStrings.xml']).toContain('A &amp; B &lt; C &gt; D "引号"')
    expect(strings).toEqual(['x&y', text])
  })

  it('只有表头没有数据时也能导出', async () => {
    await excel.export_json_to_excel({ header: ['a', 'b'], data: [], filename: 'empty' })
    expect(saved[0].filename).toBe('empty.xlsx')
    const files = await unzip(saved[0].blob)
    expect(cellsOf(files['xl/worksheets/sheet1.xml'], sharedStrings(files['xl/sharedStrings.xml']))).toEqual({
      A1: 'a',
      B1: 'b'
    })
  })

  it('不修改调用方传入的数组，未传文件名时用默认名', async () => {
    const data = [[1, 2]]
    const copy = JSON.stringify(data)
    await excel.export_json_to_excel({ header: ['a', 'b'], data })
    expect(JSON.stringify(data)).toBe(copy)
    expect(saved[0].filename).toBe('excel-list.xlsx')
  })

  it('merges 参数按区域合并单元格', async () => {
    await excel.export_json_to_excel({
      multiHeader: [['上半年', '', '', '下半年', '', '']],
      header: ['一月', '二月', '三月', '七月', '八月', '九月'],
      data: [[1, 2, 3, 7, 8, 9]],
      merges: ['A1:B1', 'D1:F1'],
      filename: 'w'
    })
    const { 'xl/worksheets/sheet1.xml': sheet } = await unzip(saved[0].blob)
    expect(sheet).toContain('<mergeCells count="2">')
    expect(sheet).toContain('<mergeCell ref="A1:B1"/>')
    expect(sheet).toContain('<mergeCell ref="D1:F1"/>')
  })
})

describe('export_table_to_excel', () => {
  const table = `
    <table id="t">
      <tr><td colspan="2">名称</td><td>值</td></tr>
      <tr><td>A</td><td>B</td><td>12</td></tr>
      <tr><td rowspan="2">合并</td><td>x</td><td>3.5</td></tr>
      <tr><td>y</td><td>文本</td></tr>
    </table>`
  let root
  beforeEach(() => {
    root = document.createElement('div')
    root.innerHTML = table
    document.body.appendChild(root)
    // jsdom 没有布局，没有实现 innerText（读到的是 undefined）；
    // 对这些没有样式、没有子元素的单元格，innerText 与 textContent 相同
    root.querySelectorAll('td').forEach(td => {
      Object.defineProperty(td, 'innerText', { value: td.textContent })
    })
  })
  afterEach(() => {
    root.remove()
  })

  it('把页面上的表格连同合并单元格一起导出，文件名固定为 test.xlsx', async () => {
    await excel.export_table_to_excel('t')
    expect(saved[0].filename).toBe('test.xlsx')

    const files = await unzip(saved[0].blob)
    const strings = sharedStrings(files['xl/sharedStrings.xml'])
    const cells = cellsOf(files['xl/worksheets/sheet1.xml'], strings)
    expect(cells).toMatchObject({
      A1: '名称',
      C1: '值',
      A2: 'A',
      B2: 'B',
      C2: '12',
      A3: '合并',
      B3: 'x',
      C3: '3.5',
      B4: 'y',
      C4: '文本'
    })
    // 合并区域：第一行的 colspan、第三行开始的 rowspan。
    // 原实现把 getAttribute 返回的字符串直接相加，rowspan="2" 在第 3 行会被算成 A3:A22
    expect(files['xl/worksheets/sheet1.xml']).toContain('<mergeCell ref="A1:B1"/>')
    expect(files['xl/worksheets/sheet1.xml']).toContain('<mergeCell ref="A3:A4"/>')
    expect(files['xl/worksheets/sheet1.xml']).not.toContain('A22')
    expect(files['xl/worksheets/sheet1.xml']).toContain('<dimension ref="A1:C4"/>')
  })

  it('最后一行的 rowspan 超出数据范围时也能导出', async () => {
    // 合并区域延伸到表格之外：被覆盖的行需要补出来，否则生成文件时会出错
    root.innerHTML = `<table id="t"><tr><td rowspan="3">合并</td><td>a</td></tr><tr><td>b</td></tr></table>`
    root.querySelectorAll('td').forEach(td => {
      Object.defineProperty(td, 'innerText', { value: td.textContent })
    })

    await excel.export_table_to_excel('t')
    expect(saved[0].filename).toBe('test.xlsx')

    const files = await unzip(saved[0].blob)
    const cells = cellsOf(files['xl/worksheets/sheet1.xml'], sharedStrings(files['xl/sharedStrings.xml']))
    expect(cells).toMatchObject({ A1: '合并', B1: 'a', B2: 'b' })
    expect(files['xl/worksheets/sheet1.xml']).toContain('<mergeCell ref="A1:A3"/>')
  })
})
