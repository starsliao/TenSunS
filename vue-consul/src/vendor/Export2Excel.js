/* eslint-disable */
// 导出 Excel。
//
// 原来用的是 xlsx（SheetJS）0.18.5：npm 上停在 2022 年，并且有两个没有修复版本的漏洞
// （GHSA-5pgg-2g8v-p4x9 ReDoS、GHSA-4r6h-8v6p-xvw6 原型污染），因此换成只负责「写入」的
// write-excel-file：它的代码里没有解析 Excel 的部分，这两类漏洞从源头上不适用。
//
// 对外的两个函数名和参数与原来一致，调用方不需要改动。
// 工作表名、默认字体（Calibri 12）、列宽的计算与换算都与原实现一致，导出文件的观感不变。
// 以 "=" 开头的字符串两版都按文本写入，不会被当作公式。
//
// 与原实现的行为差异（都只影响数据里不会出现的字符，新行为更合理）：
// - 空字符串 "" 与 null 一样写成空单元格（原实现会写一个空的字符串单元格，观感相同）。
// - 字符串里的控制字符（如 \u0000、\u0001）会被去掉（原实现会写成 _x0000_ 这样的可见文本）。
// - 形如 "_x0041_" 的字符串按原样显示（原实现会被 Excel 当成转义序列而解码成别的字符）。
import { saveAs } from 'file-saver'
import writeXlsxFile from 'write-excel-file/universal-single-thread'

// 没有用默认的 "write-excel-file/browser" 入口：它默认把压缩放到 Web Worker 里，
// 需要页面放行 blob: 形式的 worker-src，打包时也要额外处理 worker 文件。
// "universal-single-thread" 生成的文件完全一样，只是改为同步压缩；
// 导出的是当前页的列表（最多几百行），压缩耗时可忽略。

// 工作表名沿用原来的 SheetJS。
const SHEET_NAME = 'SheetJS'

// 原实现（SheetJS 默认）写入的默认字体。
const DEFAULT_FONT = { fontFamily: 'Calibri', fontSize: 12 }

// 以字符为单位计算每列宽度，算法与原实现一致：
// 空值按 10 个字符计；首个字符码点大于 255（中文等）按每字 2 个字符计，其余按每字 1 个字符计；
// 取各列在所有行上的最大值。
function getColumnChars(rows) {
  const widths = []
  rows.forEach(row => {
    row.forEach((value, index) => {
      let width
      if (value == null) {
        width = 10
      } else {
        const text = String(value)
        width = text.charCodeAt(0) > 255 ? text.length * 2 : text.length
      }
      if (widths[index] === undefined || widths[index] < width) {
        widths[index] = width
      }
    })
  })
  return widths
}

// 原实现写的是 wch（字符数），SheetJS 写文件时会换算成 Excel 的列宽单位：
// Truncate([{字符数} * {最大数字宽度} + 5] / {最大数字宽度} * 256) / 256，其中最大数字宽度取 6。
// write-excel-file 的 columns.width 是原样写入的，所以在这里做同样的换算，保证列宽与原来一致。
function charsToWidth(chars) {
  const maxDigitWidth = 6
  return Math.round(((chars * maxDigitWidth + 5) / maxDigitWidth) * 256) / 256
}

// 把 "A1:B2" 这样的区域表示换算成行列下标（从 0 开始）。
function parseRange(range) {
  const match = /^([A-Z]+)([0-9]+):([A-Z]+)([0-9]+)$/.exec(String(range).replace(/\$/g, ''))
  if (!match) {
    throw new Error(`无法识别的合并区域：${range}`)
  }
  const columnNumber = letters => {
    let number = 0
    for (const letter of letters) number = number * 26 + (letter.charCodeAt(0) - 64)
    return number - 1
  }
  return {
    top: Number(match[2]) - 1,
    left: columnNumber(match[1]),
    bottom: Number(match[4]) - 1,
    right: columnNumber(match[3])
  }
}

// write-excel-file 用「起始单元格带 columnSpan / rowSpan、被覆盖的格为 null」的方式表示合并，
// 并且要求被覆盖的每一格都真实存在（合并区域不能超出数据的范围）。
// 这里按合并区域改写数据，不修改调用方传入的数组。
// 区域有两种写法：
// - 字符串 "A1:B2"（export_json_to_excel 的 merges 参数）
// - 对象 { s: { r, c }, e: { r, c } }（行列下标从 0 开始，export_table_to_excel 使用）
function applyMerges(rows, merges) {
  const merged = rows.map(row => row.slice())
  merges.forEach(item => {
    const { top, left, bottom, right } = typeof item === 'string' ? parseRange(item) : {
      top: item.s.r,
      left: item.s.c,
      bottom: item.e.r,
      right: item.e.c
    }
    for (let row = top; row <= bottom; row++) {
      // 表格最后一行的 rowspan 会超出数据范围：把缺的行补上
      if (!merged[row]) merged[row] = []
      for (let column = left; column <= right; column++) {
        if (row === top && column === left) continue
        merged[row][column] = null
      }
    }
    const origin = merged[top][left]
    merged[top][left] = {
      value: origin,
      columnSpan: right - left + 1,
      rowSpan: bottom - top + 1
    }
  })
  return merged
}

// merges 为空（或未传）时原样使用 rows，不复制。
function write(rows, { autoWidth, merges, filename, bookType }) {
  const options = { sheet: SHEET_NAME }
  if (autoWidth) options.columns = getColumnChars(rows).map(chars => ({ width: charsToWidth(chars) }))
  const data = merges && merges.length ? applyMerges(rows, merges) : rows
  // 原实现里 bookType 只被用来改文件扩展名，内容始终是 xlsx 格式；
  // 这里保持同样的行为，避免参数被悄悄忽略。
  return writeXlsxFile(data, options, DEFAULT_FONT)
    .toBlob()
    .then(blob => {
      saveAs(blob, `${filename}.${bookType}`)
    })
}

export async function export_json_to_excel({
  multiHeader = [],
  header,
  data,
  filename,
  merges = [],
  autoWidth = true,
  bookType = 'xlsx'
} = {}) {
  filename = filename || 'excel-list'
  // 先复制每一行：原实现会 unshift 修改 data，这里不改动调用方的数组
  const rows = [...multiHeader, header, ...data].map(row => (row ? row.slice() : []))
  await write(rows, { autoWidth, merges, filename, bookType })
}

// 把页面上 id 对应的 <table> 导出为 Excel（含 rowspan / colspan 合并）。项目内目前没有调用方。
export async function export_table_to_excel(id) {
  const theTable = document.getElementById(id)
  const rows = []
  const ranges = []
  const tableRows = theTable.querySelectorAll('tr')
  for (let r = 0; r < tableRows.length; ++r) {
    const outRow = []
    const row = tableRows[r]
    const columns = row.querySelectorAll('td')
    for (let c = 0; c < columns.length; ++c) {
      const cell = columns[c]
      // getAttribute 返回的是字符串。原实现写的是 r + (rowspan || 1) - 1，
      // 其中 r + rowspan 会先做字符串拼接（第 3 行 rowspan="2" 会得到 "22"），
      // 导致合并区域被算成 A3:A22，这里显式转成数字。
      const colspan = Number(cell.getAttribute('colspan')) || 0
      const rowspan = Number(cell.getAttribute('rowspan')) || 0
      let cellValue = cell.innerText
      if (cellValue !== '' && cellValue == +cellValue) cellValue = +cellValue

      // 跳过被前面单元格的合并占据的位置
      ranges.forEach(function (range) {
        if (r >= range.s.r && r <= range.e.r && outRow.length >= range.s.c && outRow.length <= range.e.c) {
          for (let i = 0; i <= range.e.c - range.s.c; ++i) outRow.push(null)
        }
      })

      if (rowspan || colspan) {
        ranges.push({
          s: { r, c: outRow.length },
          e: { r: r + (rowspan || 1) - 1, c: outRow.length + (colspan || 1) - 1 }
        })
      }

      outRow.push(cellValue !== '' ? cellValue : null)
      // colspan 占据的后续列
      for (let k = 0; k < colspan - 1; ++k) outRow.push(null)
    }
    rows.push(outRow)
  }

  // 原实现没有为表格导出设置列宽；文件名固定为 test.xlsx
  await write(rows, { autoWidth: false, merges: ranges, filename: 'test', bookType: 'xlsx' })
}
