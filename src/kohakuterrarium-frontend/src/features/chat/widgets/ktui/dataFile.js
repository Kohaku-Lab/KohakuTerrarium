/** Data files for kt.ui ``table`` and ``chart``: CSV, TSV, JSON and JSON Lines as columns and rows. */

const NUMBER = /^-?(?:0|[1-9]\d*)(?:\.\d+)?(?:e[+-]?\d+)?$/i
const SEPARATORS = [",", "\t", ";", "|"]

export const MAX_CHART_POINTS = 1000

function cellValue(text) {
  const trimmed = text.trim()
  if (!NUMBER.test(trimmed)) return text
  const number = Number(trimmed)
  const exact = /[.e]/i.test(trimmed) || Number.isSafeInteger(number)
  return Number.isFinite(number) && exact ? number : text
}

/** The separator that occurs most in the first line, outside quotes. */
function separatorOf(text) {
  const line = text
    .slice(0, 4096)
    .split(/\r?\n/, 1)[0]
    .replace(/"[^"]*"/g, "")
  const counts = SEPARATORS.map((s) => line.split(s).length)
  return SEPARATORS[counts.indexOf(Math.max(...counts))]
}

/** Rows of string cells; quoted cells may hold separators, line breaks and ``""``. */
export function parseSeparated(text, separator) {
  const rows = []
  let row = []
  let cell = ""
  let quoted = false
  let started = false
  const endRow = () => {
    row.push(cell)
    if (row.length > 1 || row[0] !== "") rows.push(row)
    row = []
    cell = ""
    started = false
  }
  for (let i = 0; i < text.length; i++) {
    const c = text[i]
    if (quoted) {
      if (c !== '"') cell += c
      else if (text[i + 1] === '"') {
        cell += '"'
        i++
      } else quoted = false
    } else if (c === '"' && !started) {
      quoted = true
      started = true
    } else if (c === separator) {
      row.push(cell)
      cell = ""
      started = false
    } else if (c === "\n" || c === "\r") {
      if (c === "\r" && text[i + 1] === "\n") i++
      endRow()
    } else {
      cell += c
      started = true
    }
  }
  if (cell !== "" || row.length) endRow()
  return rows
}

function fromLists(lists, columns) {
  const width = lists.reduce((n, row) => Math.max(n, row.length), columns.length)
  const names = Array.from({ length: width }, (_, i) => String(columns[i] ?? `column ${i + 1}`))
  return { columns: names, rows: lists }
}

function fromRecords(records) {
  const columns = [...new Set(records.flatMap((r) => (isRecord(r) ? Object.keys(r) : [])))]
  const own = (r, key) => (isRecord(r) && Object.hasOwn(r, key) ? r[key] : null)
  return { columns, rows: records.map((r) => columns.map((key) => own(r, key))) }
}

const isRecord = (v) => Boolean(v) && typeof v === "object" && !Array.isArray(v)

function fromJson(data) {
  if (Array.isArray(data)) {
    if (!data.length) return { columns: [], rows: [] }
    if (data.every(Array.isArray)) {
      const named = data[0].every((v) => typeof v === "string")
      return fromLists(named ? data.slice(1) : data, named ? data[0] : [])
    }
    if (data.some(isRecord)) return fromRecords(data)
    return { columns: ["value"], rows: data.map((v) => [v]) }
  }
  if (!isRecord(data)) return null
  if (Array.isArray(data.rows)) {
    const names = Array.isArray(data.columns) ? data.columns : []
    if (!data.rows.every(Array.isArray)) return fromRecords(data.rows)
    return fromLists(data.rows, names)
  }
  const lists = Object.entries(data)
  if (lists.length && lists.every(([, v]) => Array.isArray(v))) {
    const length = Math.max(...lists.map(([, v]) => v.length))
    return {
      columns: lists.map(([key]) => key),
      rows: Array.from({ length }, (_, i) => lists.map(([, v]) => v[i] ?? null)),
    }
  }
  return null
}

/** ``{columns: [name], rows: [[value]]}`` of a data file, or null when it holds no table. */
export function parseDataFile(text, path) {
  const body = String(text).replace(/^\uFEFF/, "")
  if (!body.trim()) return { columns: [], rows: [] }
  try {
    if (/\.(?:jsonl|ndjson)$/i.test(path)) {
      const lines = body.split(/\r?\n/).filter((line) => line.trim())
      return fromJson(lines.map((line) => JSON.parse(line)))
    }
    if (/\.json$/i.test(path)) return fromJson(JSON.parse(body))
  } catch {
    return null
  }
  if (!/\.(?:csv|tsv|tab|txt)$/i.test(path)) return null
  const [head, ...rows] = parseSeparated(
    body,
    /\.(?:tsv|tab)$/i.test(path) ? "\t" : separatorOf(body),
  )
  return fromLists(
    rows.map((row) => row.map(cellValue)),
    head.map((name) => name.trim()),
  )
}

/** Rows with only the columns named in ``keys``, in that order; ``missing`` is a name the file lacks. */
export function pickColumns(data, keys) {
  const at = keys.map((key) => data.columns.indexOf(String(key)))
  const lost = at.indexOf(-1)
  if (lost >= 0) return { rows: [], missing: String(keys[lost]) }
  return { rows: data.rows.map((row) => at.map((i) => row[i] ?? null)), missing: "" }
}

/**
 * Chart input from a data file: labels from column ``x`` (the first by default)
 * and one series per column of ``y`` (every other numeric column by default).
 */
export function chartData(data, kind, { x = "", y = [] } = {}) {
  const label = x || data.columns[0] || ""
  const rows = data.rows.slice(0, MAX_CHART_POINTS)
  const numeric = (i) => rows.some((row) => typeof row[i] === "number")
  const names = y.length ? y : data.columns.filter((name, i) => name !== label && numeric(i))
  const picked = pickColumns({ columns: data.columns, rows }, [label, ...names])
  if (picked.missing) return { labels: [], series: [], missing: picked.missing }
  const point = (row, i) => (kind === "scatter" ? [row[0], row[i + 1]] : row[i + 1])
  return {
    labels: picked.rows.map((row) => row[0]),
    series: names.map((name, i) => ({ name, data: picked.rows.map((row) => point(row, i)) })),
    missing: "",
  }
}
