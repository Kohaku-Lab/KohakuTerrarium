/**
 * Make a kt.ui spec drawable despite local problems.
 *
 * ``validateSpec`` reports every problem of a spec. Instead of refusing the
 * whole block, ``repairSpec`` fixes each problem where it is: a bad optional
 * prop is dropped, a bad node is replaced by a small "skipped" placeholder and
 * a bad top-level part (computed value, reserved state key, title, layout) is
 * dropped. Only a missing or unusable ``root`` stays fatal.
 */

import { propKind, validateSpec } from "./validate.js"
import { translate } from "@/platform/i18n/i18n"

const english = (key, params) => translate("en", key, params)

const MAX_ROUNDS = 8
const TOP_LEVEL_DROPPABLE = new Set(["title", "layout", "version"])

/** ``"root.children[0].tone"`` → ``["root", "children", 0, "tone"]``. */
export function pathSegments(path) {
  const out = []
  for (const part of String(path).split(".")) {
    const match = /^([^[]*)((?:\[\d+\])*)$/.exec(part)
    if (!match) {
      out.push(part)
      continue
    }
    if (match[1]) out.push(match[1])
    for (const index of match[2].matchAll(/\[(\d+)\]/g)) out.push(Number(index[1]))
  }
  return out
}

function isNode(value) {
  return Boolean(value) && typeof value === "object" && !Array.isArray(value) && "type" in value
}

function plainText(message) {
  return String(message).replaceAll("{{", "{ {").replaceAll("}}", "} }")
}

function placeholder(t, message, asTab) {
  const note = {
    type: "callout",
    tone: "warning",
    value: t("chat.inlineUi.partFailed", { error: plainText(message) }),
  }
  return asTab ? { type: "tab", label: t("chat.inlineUi.partSkipped"), children: [note] } : note
}

/** The deepest component on ``segs`` and the segments left after it. */
function locate(spec, segs) {
  let value = spec
  let node = null
  let nodeAt = -1
  let parent = null
  for (let i = 0; i < segs.length; i++) {
    if (isNode(value)) {
      node = value
      nodeAt = i
    }
    if (value === null || typeof value !== "object" || !(segs[i] in value)) break
    parent = value
    value = value[segs[i]]
    if (i === segs.length - 1 && isNode(value)) {
      node = value
      nodeAt = i + 1
    }
  }
  return { node, rest: node ? segs.slice(nodeAt) : segs, holder: parent }
}

function replaceAt(spec, segs, replacement) {
  let value = spec
  for (const seg of segs.slice(0, -1)) value = value[seg]
  value[segs[segs.length - 1]] = replacement
}

/** Fix one ``[path, message]`` problem in place; returns false when it cannot be fixed. */
function fixOne(spec, path, message, t) {
  const segs = pathSegments(path)
  const [top] = segs
  if (top !== "root") {
    if ((top === "computed" || top === "state") && segs.length >= 2) {
      if (spec[top] && typeof spec[top] === "object") delete spec[top][segs[1]]
      return true
    }
    if (
      segs.length === 1 &&
      (TOP_LEVEL_DROPPABLE.has(top) || !["root", "state", "computed"].includes(top))
    ) {
      delete spec[top]
      return true
    }
    return false
  }
  const { node, rest } = locate(spec, segs)
  if (!node) return false
  const nodeSegs = segs.slice(0, segs.length - rest.length)
  if (rest.length === 0 || (rest.length === 1 && rest[0] === "type")) {
    if (nodeSegs.length <= 1) return false
    const parentKind =
      typeof nodeSegs[nodeSegs.length - 1] === "number" ? nodeSegs[nodeSegs.length - 2] : null
    replaceAt(
      spec,
      nodeSegs,
      placeholder(t, message, parentKind === "children" && locateParentIsTabs(spec, nodeSegs)),
    )
    return true
  }
  const [prop, index] = rest
  const kind = propKind(node.type, prop)
  if (
    (kind?.kind === "children" || kind?.kind === "tabs") &&
    typeof index === "number" &&
    Array.isArray(node[prop])
  ) {
    node[prop][index] = placeholder(t, message, kind.kind === "tabs")
    return true
  }
  if (kind?.kind === "child") {
    node[prop] = placeholder(t, message, false)
    return true
  }
  if (!kind || (!kind.required && prop in node)) {
    delete node[prop]
    return true
  }
  if (nodeSegs.length <= 1) return false
  replaceAt(spec, nodeSegs, placeholder(t, message, locateParentIsTabs(spec, nodeSegs)))
  return true
}

function locateParentIsTabs(spec, nodeSegs) {
  if (nodeSegs.length < 3 || typeof nodeSegs[nodeSegs.length - 1] !== "number") return false
  let value = spec
  for (const seg of nodeSegs.slice(0, -2)) value = value?.[seg]
  return isNode(value) && propKind(value.type, nodeSegs[nodeSegs.length - 2])?.kind === "tabs"
}

/**
 * ``{spec, skipped, fatal}``: a drawable copy of ``spec`` with every local
 * problem fixed, the ``[path, message]`` problems that were skipped, and the
 * problems that make the whole block undrawable (empty when it can be drawn).
 * ``t`` words the notes left in place of what could not be drawn.
 */
export function repairSpec(spec, t = english) {
  if (!spec || typeof spec !== "object") return { spec, skipped: [], fatal: validateSpec(spec) }
  // A spec is JSON data; a JSON copy also reads through reactive proxies.
  const work = JSON.parse(JSON.stringify(spec))
  const skipped = []
  for (let round = 0; round < MAX_ROUNDS; round++) {
    const errors = validateSpec(work)
    if (!errors.length) return { spec: work, skipped, fatal: [] }
    for (const [path, message] of errors) {
      if (!fixOne(work, path, message, t)) return { spec: work, skipped, fatal: [[path, message]] }
      skipped.push([path, message])
    }
  }
  const left = validateSpec(work)
  return { spec: work, skipped, fatal: left }
}
