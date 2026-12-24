/**
 * What a model does unless something else is chosen: the option of a variation group whose
 * values its own fields hold. Fields are those of the editor form, with `extra_body` as text.
 */

import { parsePatchValue } from "@/features/settings/models/variationModel"

const ROOTS = ["temperature", "reasoning_effort", "service_tier", "extra_body"]

const isUnset = (value) => value === undefined || value === null || value === ""

function bodyOf(fields) {
  try {
    return JSON.parse(fields.extra_body || "{}") || {}
  } catch {
    return {}
  }
}

function read(fields, path) {
  const [root, ...rest] = path.split(".")
  if (root !== "extra_body") return rest.length ? undefined : fields[root]
  return rest.reduce((node, key) => node?.[key], bodyOf(fields))
}

function write(fields, path, value) {
  const [root, ...rest] = path.split(".")
  if (root !== "extra_body") {
    fields[root] = isUnset(value) ? (root === "temperature" ? null : "") : value
    return
  }
  const body = bodyOf(fields)
  const nodes = [body]
  for (const key of rest.slice(0, -1)) {
    const node = nodes.at(-1)
    if (typeof node[key] !== "object" || node[key] === null) node[key] = {}
    nodes.push(node[key])
  }
  if (isUnset(value)) delete nodes.at(-1)[rest.at(-1)]
  else nodes.at(-1)[rest.at(-1)] = value
  for (let i = nodes.length - 1; i > 0; i--)
    if (!Object.keys(nodes[i]).length) delete nodes[i - 1][rest[i - 1]]
  fields.extra_body = JSON.stringify(body, null, 2)
}

const pathsOf = (group) => [
  ...new Set(group.options.flatMap((option) => option.patches.map((patch) => patch.path))),
]

/** Whether a usual option of `group` can be kept in the fields of a model. */
export function canBeUsual(group) {
  const paths = pathsOf(group)
  return (
    Boolean(group.name) &&
    paths.length > 0 &&
    paths.every((path) => ROOTS.includes(path.split(".", 1)[0]) && path !== "extra_body")
  )
}

/** The name of the option that `fields` hold, "" when they hold none, null for other values. */
export function usualOption(fields, group) {
  const paths = pathsOf(group)
  const wants = (option) =>
    new Map(option.patches.map((p) => [p.path, parsePatchValue(p.type, p.value).value]))
  const holds = (option) => {
    const values = wants(option)
    return paths.every((path) => {
      const now = read(fields, path)
      return values.has(path)
        ? JSON.stringify(now) === JSON.stringify(values.get(path))
        : isUnset(now)
    })
  }
  const option = group.options.find((one) => one.name && holds(one))
  if (option) return option.name
  return paths.every((path) => isUnset(read(fields, path))) ? "" : null
}

/** Make `name` the usual option of `group` in `fields`; "" leaves it to the model. */
export function chooseUsual(fields, group, name) {
  for (const path of pathsOf(group)) write(fields, path, undefined)
  const option = group.options.find((one) => one.name === name)
  for (const patch of option?.patches || []) {
    const parsed = parsePatchValue(patch.type, patch.value)
    if (parsed.ok) write(fields, patch.path, parsed.value)
  }
}
