/** What the options of a model are called, wherever a model is shown with them. */

import { formatContext, parseContext } from "@/features/models/inventory/contextLength"
import { modelName } from "@/features/models/inventory/modelName"
import { findEntry, parseSelector, providerOf } from "@/features/models/named/selector"

const NAMED = ["reasoning", "effort", "speed", "mode", "thinking", "cache"]
// The names other programs have for the same.
const SAME_AS = { reasoning_effort: "effort", thought_level: "thinking" }

/** The name of a group of options, that of the model itself where there is no word for it. */
export function optionTitle(group, t) {
  const name = SAME_AS[group] || group
  return NAMED.includes(name) ? t(`modelOption.${name}`) : name.replaceAll("_", " ")
}

const valueAt = (row, path) => path.split(".").reduce((node, key) => node?.[key], row)
const isUnset = (value) => value === undefined || value === null || value === ""

/** Whether the model `row` of the inventory does what `option` of `group` says without being told. */
function isUsual(row, group, option) {
  const options = row?.variation_groups?.[group]
  const wants = options?.[option]
  if (!wants) return false
  const paths = new Set(Object.values(options).flatMap((one) => Object.keys(one || {})))
  if (!paths.size) return false
  return [...paths].every((path) => {
    const now = valueAt(row, path)
    return path in wants ? JSON.stringify(now) === JSON.stringify(wants[path]) : isUnset(now)
  })
}

/** The option of `group` that the model `row` goes by when nothing is chosen, "" when that is not known. */
export const usualOption = (row, group) =>
  Object.keys(row?.variation_groups?.[group] || {}).find((one) => isUsual(row, group, one)) || ""

/** Of the options chosen for a model, `{group: option}`, those the model `row` does not have anyway. */
function unusual(selections, row) {
  const found = []
  for (const [group, option] of Object.entries(selections || {})) {
    const size = group === "context" && !row?.variation_groups?.context && parseContext(option)
    if (size) {
      if (size !== row?.max_context) found.push({ group, size })
    } else if (!isUsual(row, group, option)) {
      found.push({ group, option })
    }
  }
  return found
}

/** The options `selections` of the model `row` as {title, value} to read, without its usual ones. */
export const optionWords = (selections, row, t) =>
  unusual(selections, row).map(({ group, option, size }) =>
    size
      ? { title: t("switcher.context"), value: formatContext(size) }
      : { title: optionTitle(group, t), value: option },
  )

/** They in one line, with their titles or, `short`, without. */
export const optionLine = (words, short = false) =>
  words.map(({ title, value }) => (short ? value : `${title} ${value}`)).join(" · ")

/** The model `selector` names among `models`, and its options, in one line. */
export function modelLine(selector, models, t) {
  const { provider, name, selections } = parseSelector(selector)
  const called = modelName(provider ? `${provider}/${name}` : name, models)
  return [called, optionLine(optionWords(selections, findEntry(models, selector), t))]
    .filter(Boolean)
    .join(" · ")
}

/** Whether two selectors mean the same model with the same options, said or usual. */
export function sameChoice(one, other, models) {
  if (!one || !other) return false
  const meant = (selector) => {
    const { provider, name, selections } = parseSelector(selector)
    const named = findEntry(models, selector)
    const row = named && (!provider || providerOf(named) === provider) ? named : null
    const options = unusual(selections, row).map(
      ({ group, option, size }) => `${group}=${size || option}`,
    )
    const model = row ? [providerOf(row), row.name] : [provider, name]
    return [...model, ...options.sort()].join("\n")
  }
  return meant(one) === meant(other)
}
