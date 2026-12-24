/**
 * What single components need before they can be drawn: a quiz its answer, a table its
 * columns, a chart its series, and the shapes in which models give them.
 *
 * Twin of ``kohakuterrarium/builtins/kt_ui/markup/finish.py``. ``finish`` gives the spec
 * nodes for one component, or null when nothing of it can be drawn.
 */

import { Children, entries, entry, isObject, isTemplate, numbers } from "./entries.js"
import { clean, decode, markdown, textNode } from "./inline.js"
import { isElement } from "./lex.js"
import { Unread, constant, display, isName, numberOf, readExpr } from "./values.js"
import { COMPONENTS, INPUT_TYPES, LISTS, PROPS, own, plain } from "./words.js"

const MAX_GALLERY_ITEMS = 48
const MAX_COMPARE_ITEMS = 6
const OUTWARD_URL = /^https?:\/\/[^\s<>"']+$/i
const LETTERS = "abcdefgh"
const MARKS = ["**", "`", "]("]
const ROWS = ["tr", "row"]
const CELLS = ["td", "th", "cell"]
const DRAWN = Symbol("drawn")

/** Attributes that are no prop but that a component can still use. */
export const EXTRA = {
  ...Object.fromEntries(INPUT_TYPES.map((kind) => [kind, ["value"]])),
  button: ["href"],
  tabs: ["items"],
  accordion: ["items"],
  timer: ["minutes", "hours"],
  quiz: ["questions"],
  card: ["footer"],
}

const isOutward = (value) => typeof value === "string" && OUTWARD_URL.test(value)
const isNested = (value) => value !== null && typeof value === "object"
const lines = (items, ordered) =>
  items.map((item, i) => (ordered ? `${i + 1}. ` : "- ") + item).join("\n")

function orNull(read) {
  try {
    return read()
  } catch (err) {
    if (!(err instanceof Unread)) throw err
    return null
  }
}

/** What an attribute holds, before any prop has a say: a constant, or null. */
function constantOf(attr, values) {
  if (!attr || attr.kind === "bare") return null
  const text = attr.value.trim()
  if (attr.kind === "str" && !/^[[{]/.test(text)) return values.template(decode(attr.value))
  return orNull(() => values.fill(constant(readExpr(text))))
}

const wordFor = (kind, name) => own(PROPS[kind], plain(name)) || plain(name)

// ── content ───────────────────────────────────────────────────────────────

const needsValue = ({ out }) => (out.value ? [out] : [])

function stat({ out }) {
  const key = !out.value && ["hint", "label"].find((name) => out[name])
  if (key) {
    out.value = out[key]
    delete out[key]
  }
  return needsValue({ out })
}

function callout({ out }) {
  if (!out.value && out.title) {
    out.value = out.title
    delete out.title
  }
  return needsValue({ out })
}

function icon({ out, rest }) {
  if ("name" in out) return [out]
  const said = [rest.emoji?.value, out.label].filter(Boolean).join(" ")
  return said ? [textNode(said)] : []
}

function image({ out }) {
  if (!out.src) return null
  if (isOutward(out.src)) return [{ type: "link", href: out.src, label: out.alt || out.src }]
  return [out]
}

function link({ out }) {
  const { href = "", label = "" } = out
  if (isOutward(href) || /^(?:https?:\/\/|\{\{)/i.test(href)) return [out]
  const said = label && href ? `${label} (${href})` : label || href
  return said ? [textNode(said)] : null
}

function chunks(out, items, size) {
  const made = []
  for (let i = 0; i < items.length; i += size)
    made.push({ ...out, items: items.slice(i, i + size) })
  return made
}

function gallery({ out }) {
  if (!Array.isArray(out.items)) return out.items ? [out] : null
  const kept = []
  const linked = []
  for (const item of out.items) {
    const src = isObject(item) ? item.src : item
    if (typeof src !== "string" || !src) continue
    const caption = isObject(item) ? item.caption || item.alt : ""
    if (isOutward(src)) linked.push({ type: "link", href: src, label: caption || src })
    else kept.push(item)
  }
  if (!kept.length && !linked.length) return null
  return [...chunks(out, kept, MAX_GALLERY_ITEMS), ...linked]
}

function compare({ out }) {
  if (!Array.isArray(out.items)) return out.items ? [out] : null
  return out.items.length ? chunks(out, out.items, MAX_COMPARE_ITEMS) : null
}

function list({ out }) {
  let { items } = out
  if (isObject(items)) items = Object.entries(items).map(([k, v]) => `${k}: ${display(v)}`)
  if (Array.isArray(items)) {
    items = items.map(said)
    const marked = items.some((t) => typeof t === "string" && MARKS.some((m) => t.includes(m)))
    if (marked) return [textNode(lines(items.map(display), out.ordered === true))]
  }
  if (!items || !items.length) return null
  out.items = items
  return [out]
}

/** An entry of a plain list as text. */
function said(item) {
  if (Array.isArray(item)) return display(item)
  if (!isObject(item)) return item
  const field = entry("step", item)
  if (field.title && Object.keys(item).length <= 2)
    return field.detail ? `${field.title}: ${field.detail}` : field.title
  return Object.entries(item)
    .map(([key, value]) => `${key}: ${display(value)}`)
    .join(", ")
}

/** A component that only needs its list. */
function withEntries({ out }) {
  const props = COMPONENTS[out.type]
  const key = Object.keys(props).find((name) => props[name].kind === "list")
  return out[key]?.length ? [out] : null
}

// ── tables and charts ─────────────────────────────────────────────────────

function table({ out }) {
  if ("src" in out) return [out]
  let { columns, rows } = out
  if (isObject(rows))
    rows = Object.entries(rows).map(([key, row]) =>
      isObject(row) ? { "": key, ...row } : [key, ...(Array.isArray(row) ? row : [row])],
    )
  if (!columns?.length && !rows?.length) return null
  rows ??= []
  if (Array.isArray(rows)) {
    rows = rows.map(rowOf)
    if (!columns?.length) columns = columnsOf(rows)
    else if (Array.isArray(columns)) matchKeys(columns, rows)
  }
  return [{ ...out, columns: columns || [], rows }]
}

function rowOf(row) {
  if (typeof row === "string" && row.includes("|"))
    return row
      .trim()
      .replace(/^\|+|\|+$/g, "")
      .split("|")
      .map((cell) => cell.trim())
  if (Array.isArray(row)) return row.map(cellOf)
  if (!isObject(row)) return row
  const cells = [row.cells, row.values].find(Array.isArray)
  if (cells && Object.keys(row).length === 1) return rowOf(cells)
  return Object.fromEntries(Object.entries(row).map(([key, value]) => [key, cellOf(value)]))
}

function cellOf(value) {
  if (isObject(value))
    return Object.entries(value)
      .map(([key, v]) => `${key}: ${display(v)}`)
      .join(", ")
  return Array.isArray(value) ? display(value) : value
}

function columnsOf(rows) {
  const keys = new Set(rows.filter(isObject).flatMap(Object.keys))
  if (keys.size) return [...keys]
  const width = Math.max(0, ...rows.map((row) => (Array.isArray(row) ? row.length : 1)))
  return Array.from({ length: width }, (_, i) => ({ key: `column${i + 1}`, label: " " }))
}

/** Finds the key of a column in its rows when it is written another way there. */
function matchKeys(columns, rows) {
  const found = new Set(rows.filter(isObject).flatMap(Object.keys))
  if (!found.size) return
  const keys = columns.map((column) => (isObject(column) ? column.key : column))
  const free = [...found].filter((key) => !keys.includes(key))
  const short = (name) => plain(name).replaceAll(" ", "")
  const byPlain = new Map(free.map((key) => [short(key), key]))
  const unmet = keys.map((_, i) => i).filter((i) => !found.has(keys[i]))
  const byPlace = unmet.length === keys.length && keys.length === found.size
  for (const i of unmet) {
    const column = isObject(columns[i]) ? columns[i] : { label: display(columns[i]) }
    const name = [column.key, column.label].find(
      (one) => typeof one === "string" && byPlain.has(short(one)),
    )
    const key = name !== undefined ? byPlain.get(short(name)) : byPlace ? free[i] : undefined
    if (key !== undefined) columns[i] = { ...column, key, label: column.label || display(keys[i]) }
  }
}

function chart({ node, out }) {
  if (!("kind" in out))
    out.kind = node.attrs.some((attr) => wordFor("chart", attr.name) === "kind") ? "" : "bar"
  if (!("src" in out)) {
    let { labels, series } = out
    if (series !== undefined && !isTemplate(series))
      [labels, series] = seriesOf(out, labels, series)
    if (!series?.length) return null
    if (isObject(labels)) labels = Object.values(labels)
    if (labels !== undefined) out.labels = labels
    out.series = series
    if (!out.kind && !isComputed(series)) return [asTable(out)]
  }
  out.kind ||= "bar"
  return [out]
}

/** Whether the length of the data is only known when it is drawn. */
const isComputed = (series) =>
  isTemplate(series) || series.some((one) => isObject(one) && isTemplate(one.data))

const DATA_WORDS = ["data", "value", "values", "points", "y"]
const isData = (key) => DATA_WORDS.includes(plain(key))

/** Labels and series from the shapes other chart libraries take. */
function seriesOf(out, labels, series) {
  if (isObject(series)) {
    const values = Object.values(series)
    if (values.length && !values.some(isNested))
      return [Object.keys(series), [{ name: "", data: numbers(values) }]]
    if ("datasets" in series) return [series.labels ?? labels, entries("series", series.datasets)]
  }
  if (Array.isArray(series) && series.length && series.every(isObject)) {
    const known = series.map((item) => entry("series", { ...item }))
    const single = !series.some((item, i) => isSeries(item, known[i]))
    const pairs = series.every((item, i) => Object.keys(item).length === 2 && "name" in known[i])
    const withData = series.every((item) => Object.keys(item).some(isData))
    if (single && pairs && withData && out.kind !== "gauge")
      return [
        known.map((made) => made.name),
        [
          {
            name: "",
            data: known.map(({ data }) => (isTemplate(data) ? data : (data[0] ?? null))),
          },
        ],
      ]
    if (single && !series.some((item) => Object.keys(item).some(isData)))
      return fromRows(series, out.x)
  }
  return [labels, entries("series", series)]
}

/** Whether ``item``, read as ``made``, holds several values and not one point. */
function isSeries(item, made) {
  if (Object.values(item).some(isNested)) return true
  if (!isTemplate(made.data)) return made.data.length > 1
  return Object.keys(item).some((key) => ["data", "values", "points"].includes(plain(key)))
}

/** ``[{month: "Jan", sales: 3}]``: a label and a number for each series in every row. */
function fromRows(rows, x) {
  const keys = [...new Set(rows.flatMap(Object.keys))]
  const first = keys.includes(x)
    ? x
    : (keys.find((key) => rows.some((row) => typeof row[key] === "string")) ?? keys[0])
  return [
    rows.map((row) => row[first] ?? null),
    keys
      .filter((key) => key !== first)
      .map((name) => ({ name, data: numbers(rows.map((row) => row[name] ?? null)) })),
  ]
}

/** The data of a chart nobody can draw. */
function asTable(out) {
  const series = Array.isArray(out.series) ? out.series.filter(isObject) : []
  const labels = Array.isArray(out.labels) ? out.labels : []
  const dataOf = (one) => (Array.isArray(one.data) ? one.data : [])
  const length = Math.max(labels.length, ...series.map((one) => dataOf(one).length))
  return {
    type: "table",
    columns: [
      { key: "label", label: " " },
      ...series.map((one, i) => ({ key: `s${i}`, label: display(one.name || " ") })),
    ],
    rows: Array.from({ length }, (_, i) => [
      labels[i] ?? "",
      ...series.map((one) => dataOf(one)[i] ?? ""),
    ]),
  }
}

// ── quizzes ───────────────────────────────────────────────────────────────

/** Takes the options and the questions out of what is inside a quiz. */
export function quizChildren(block, children, out, values) {
  const reader = childReader(block, values)
  const kept = []
  const options = []
  for (const child of children) {
    const name = isElement(child) ? child.name : ""
    if (["option", "choice", "li", "item"].includes(name)) {
      let [option] = reader.entries("option", [child]).slice(-1)
      if (!option) continue
      const marked = child.attrs.some(
        (a) => ["correct", "answer", "iscorrect"].includes(plain(a.name)) && a.value !== "false",
      )
      if (marked) {
        const said = ["value", "label"].filter((key) => option[key] !== undefined)
        if (!said.length) continue
        out.answer = display(option[said[0]])
        option = Object.fromEntries(said.map((key) => [key, option[key]]))
      }
      options.push(option)
    } else if (["options", "choices", "list", "ul", "ol"].includes(name)) {
      quizChildren(block, child.children, out, values)
    } else if (name === "question" && child.children.some(isElement)) {
      const inner = {}
      const left = quizChildren(block, child.children, inner, values)
      const said = reader.entry("question", { ...child, children: left })
      out.questions = [...(out.questions || []), { ...said, ...inner }]
    } else kept.push(child)
  }
  if (options.length) out.options = options
  return kept
}

function quiz({ node, out, rest, values }) {
  const several = out.questions || constantOf(rest.questions, values)
  delete out.questions
  if (several && (!Array.isArray(several) || several.length)) {
    const title = out.question
    return [
      ...(title ? [{ type: "heading", level: 3, value: title }] : []),
      ...entries("question", several).flatMap(oneQuiz),
    ]
  }
  const attr = node.attrs.find((one) => wordFor("quiz", one.name) === "answer")
  if (attr?.kind === "expr") out.answer = numberOf(attr.value) ?? out.answer
  return oneQuiz(out)
}

function oneQuiz(out) {
  const options =
    "options" in out && !isTemplate(out.options) ? entries("option", out.options) : out.options
  const question = display(out.question ?? "")
  const made = { type: "quiz", question, options }
  if ("visible" in out) made.visible = out.visible
  if (out.explain) made.explain = display(out.explain)
  if (Array.isArray(options) && options.length && question) {
    const answer = answerOf(options, out.answer)
    if (answer !== null) return [{ ...made, answer }]
  } else if (isTemplate(options) && typeof out.answer === "string")
    return [{ ...made, answer: out.answer }]
  const labels = Array.isArray(options) ? options.map(labelOf) : []
  return [textNode([question, lines(labels, false), made.explain].filter(Boolean).join("\n\n"))]
}

const valueOf = (option) => display(isObject(option) ? option.value : option)
const labelOf = (option) => display(isObject(option) ? (option.label ?? option.value) : option)

/** The value of the option that ``answer`` means: its value, label, letter or index. */
function answerOf(options, answer) {
  if (Array.isArray(answer)) answer = answer.length === 1 ? answer[0] : null
  if (answer === null || answer === undefined) return null
  const values = options.map(valueOf)
  const labels = options.map(labelOf)
  if (typeof answer === "number") {
    const shown = display(answer)
    return values.includes(shown) ? shown : (values[Math.trunc(answer)] ?? null)
  }
  const said = display(answer).trim().toLowerCase()
  for (const known of [values, labels]) {
    const at = known.findIndex((text) => text.trim().toLowerCase() === said)
    if (at >= 0) return values[at]
  }
  const short = said.replace(/[.)]+$/, "")
  if (short.length === 1 && LETTERS.includes(short) && LETTERS.indexOf(short) < values.length)
    return values[LETTERS.indexOf(short)]
  const tails = values.filter((_, i) => said.length > 1 && labels[i].toLowerCase().endsWith(said))
  return tails.length === 1 ? tails[0] : null
}

// ── layout, inputs and actions ────────────────────────────────────────────

/** ``children`` with the tabs that stand among them in a ``tabs`` of their own. */
export function tabsIn(children) {
  const out = []
  let loose = null
  for (const child of children) {
    if (child.type !== "tab") {
      loose = null
      out.push(child)
    } else if (loose) loose.children.push(child)
    else out.push((loose = { type: "tabs", children: [child] }))
  }
  return out
}

/** ``items={[{title, content}]}`` of tabs and accordions as nodes. */
function panels({ rest, values }, kind, key) {
  const items = constantOf(rest.items, values)
  return (Array.isArray(items) ? items : []).filter(isObject).flatMap((item) => {
    const name = Object.keys(item).find((one) => wordFor(kind, one) === key)
    const words = Object.entries(item)
      .filter(([k, v]) => k !== name && (typeof v === "string" || Array.isArray(v)))
      .map(([, v]) => v)
    if (name === undefined || !words.length) return []
    const inside = words.map((v) =>
      Array.isArray(v) ? { type: "list", items: v.map(display) } : textNode(v),
    )
    return [{ type: kind, [key]: display(item[name]), children: inside }]
  })
}

function tabs(given) {
  const { out } = given
  const children = [...(out.children || []), ...panels(given, "tab", "label")]
  if (!children.some((child) => child.type === "tab"))
    return children.length ? [{ ...out, type: "stack", children }] : null
  const made = []
  for (const child of children) {
    if (child.type === "tab") made.push(child)
    else if (made.length) (made.at(-1).children ||= []).push(child)
    else made.push({ type: "tab", label: "…", children: [child] })
  }
  return [{ ...out, children: made }]
}

function container({ out }) {
  out.children = tabsIn(out.children || [])
  return [out]
}

function tab({ out }) {
  out.label ??= "…"
  return container({ out })
}

function card({ out, rest, values }) {
  container({ out })
  if (rest.emoji) out.title = `${rest.emoji.value} ${out.title || ""}`.trim()
  const footer = display(constantOf(rest.footer, values) ?? "")
  if (footer) out.children.push({ type: "text", value: footer, size: "sm", muted: true })
  return [out]
}

function accordion(given) {
  const { out } = given
  const made = panels(given, "accordion", "title")
  if (made.length) return [...made, ...tabsIn(out.children || [])]
  container({ out })
  if ("title" in out) return [out]
  delete out.open
  if (out.children.every((child) => child.type === "accordion")) return out.children
  return [{ ...out, type: "section" }]
}

function each({ out }) {
  if (!isName(out.as)) delete out.as
  return "items" in out && "child" in out ? [out] : null
}

function input({ block, out, rest }) {
  if (out.type === "slider") {
    out.min ??= 0
    out.max ??= 100
  }
  if ((out.type === "select" || out.type === "radio") && !out.options?.length) return null
  block.bound(out, rest)
  return [out]
}

function button({ node, out, rest, values }) {
  if (rest.href) {
    const href = orNull(() => values.read("href", COMPONENTS.link.href, rest.href)) ?? ""
    return link({ out: { type: "link", href, label: out.label || "", style: "button" } })
  }
  const bare = node.attrs.some((attr) => plain(attr.name) === "send" && attr.kind === "bare")
  if (bare && "label" in out) out.message = out.label
  out.label ??= out.message ?? ""
  return out.label ? [out] : []
}

function form({ out }) {
  const children = tabsIn(out.children || [])
  if (!("message" in out)) {
    // a form that is sent by the button inside it
    const at = children.findLastIndex((child) => child.type === "button" && !("set" in child))
    if (at >= 0) {
      const [sender] = children.splice(at, 1)
      out.submit ??= sender.label
      if ("message" in sender) out.message = sender.message
    }
  }
  out.children = children
  out.message ??=
    boundIn(children)
      .map(([name, label]) => `${label || name}: {{ ${name} }}`)
      .join("\n") || display(out.submit ?? "OK")
  return [out]
}

function boundIn(children) {
  return children.flatMap((child) => [
    ...(INPUT_TYPES.includes(child.type) ? [[child.bind, child.label || ""]] : []),
    ...boundIn(child.children || []),
  ])
}

function timer({ out, rest, values }) {
  for (const [name, factor] of [
    ["minutes", 60],
    ["hours", 3600],
  ]) {
    let found = constantOf(rest[name], values)
    if (typeof found === "string") found = numberOf(found)
    if (typeof found === "number" && !("seconds" in out))
      out.seconds = Math.min(found * factor, 604800)
  }
  return (out.mode ?? "countdown") === "countdown" && !("seconds" in out) ? null : [out]
}

const forEachOf = (kinds, fn) => Object.fromEntries(kinds.map((kind) => [kind, fn]))
const FINISH = {
  ...forEachOf(INPUT_TYPES, input),
  ...forEachOf(["steps", "timeline", "tree", "kv"], withEntries),
  ...forEachOf(["text", "heading", "badge", "quote", "code", "copy"], needsValue),
  ...forEachOf(["stack", "grid", "section"], container),
  accordion,
  button,
  callout,
  card,
  chart,
  compare,
  each,
  form,
  gallery,
  icon,
  image,
  link,
  list,
  quiz,
  stat,
  tab,
  table,
  tabs,
  timer,
}

/** The nodes that draw one component, or null when it cannot be drawn. */
export function finish(block, node, out, rest, values) {
  const kind = out.type
  if (rest.hidden && !("visible" in out)) {
    const hidden = orNull(() => values.read("visible", { kind: "bool" }, rest.hidden))
    if (typeof hidden === "string") out.visible = `{{ not (${hidden.trim().slice(2, -2).trim()}) }}`
    else if (hidden !== null) out.visible = !hidden
  }
  if (out[DRAWN]) return out[DRAWN]
  for (const name of Object.keys(COMPONENTS[kind])) {
    const shape = own(LISTS, `${kind}.${name}`)
    if (
      shape &&
      name in out &&
      !isTemplate(out[name]) &&
      shape !== "series" &&
      shape !== "question"
    )
      out[name] = entries(shape, out[name])
  }
  const make = own(FINISH, kind)
  const made = make ? make({ block, node, out, rest, values }) : [out]
  const whole = made?.every((one) =>
    Object.entries(own(COMPONENTS, one.type) || {}).every(([k, p]) => !p.required || k in one),
  )
  return whole ? made : null
}

// ── entries inside a component ────────────────────────────────────────────

function childReader(block, values) {
  const read = (attr) => {
    if (attr.kind === "bare") return true
    if (attr.kind === "str") return values.template(decode(attr.value))
    return orNull(() => {
      const found = values.expr(attr.value)
      return found.names.size ? `{{ ${found.source} }}` : values.fill(constant(found))
    })
  }
  return new Children(read, (node) => block.wordsOf(node, values))
}

/** Reads what stands inside a component that takes a list; gives what is left over. */
export function listChildren(block, node, children, out, values) {
  const { kind } = node
  const inner = children.filter(isElement)
  const props = COMPONENTS[kind]
  const key =
    { table: "rows", chart: "series" }[kind] ||
    Object.keys(props).find((name) => props[name].kind === "list")
  if (key in out) return block.nodes(children, values)
  if (!inner.length && (kind === "list" || kind === "table")) {
    const words = values.template(clean(markdown(children.map((c) => c.text).join(""))))
    out[DRAWN] = words ? [textNode(words)] : []
  } else if (kind === "list") {
    const drawn = block.bullets(inner, values, node.name === "ol" || out.ordered === true)
    out[DRAWN] = drawn[0]?.type === "list" ? [{ ...out, ...drawn[0] }] : drawn
  } else if (kind === "table") tableChildren(block, inner, out, values)
  else if (kind !== "chart" || inner.length)
    out[key] = childReader(block, values).entries(LISTS[`${kind}.${key}`], children)
  return []
}

function tableChildren(block, inner, out, values) {
  const reader = childReader(block, values)
  const rows = []
  const columns = []
  const walk = (node, head) => {
    const cells = node.children.filter((c) => isElement(c) && CELLS.includes(c.name))
    if (["column", "col"].includes(node.name) && (node.attrs.length || node.children.length)) {
      columns.push(...reader.entries("column", [node]))
    } else if (ROWS.includes(node.name) && !cells.length) {
      rows.push(
        node.attrs.length
          ? Object.fromEntries(node.attrs.map((a) => [a.name, reader.valueOf(a)]))
          : [block.wordsOf(node, values)],
      )
    } else if (cells.length) {
      const made = cells.map((cell) => block.wordsOf(cell, values))
      if ((head || cells.every((cell) => cell.name === "th")) && !columns.length)
        columns.push(...titles(made))
      else rows.push(made.map(numberCell))
    } else
      for (const child of node.children)
        if (isElement(child)) walk(child, head || node.name === "thead")
  }
  for (const node of inner) walk(node, node.name === "thead")
  if (columns.length && !("columns" in out)) out.columns = columns
  out.rows = rows
}

function titles(names) {
  if (new Set(names).size === names.length && names.every(Boolean)) return names
  return names.map((name, i) => ({ key: `column${i + 1}`, label: name || " " }))
}

/** A cell that is nothing but a number, so that a column of them sorts as numbers. */
const numberCell = (text) =>
  /^-?(?:\d+\.?\d*|\.\d+)$/.test(text) && !text.startsWith("0") ? (numberOf(text) ?? text) : text
