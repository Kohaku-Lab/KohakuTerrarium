/** What the options of a model are called, wherever a model is shown with them. */

import { formatContext } from "@/features/models/inventory/contextLength"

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

/**
 * The options chosen for a model, `{group: option}`, as {title, value} to read; those the model
 * `row` has anyway are left out.
 */
export function optionWords(selections, row, t) {
  const words = []
  for (const [group, option] of Object.entries(selections || {})) {
    const size = group === "context" && !row?.variation_groups?.context && formatContext(option)
    if (size) {
      if (size !== formatContext(row?.max_context))
        words.push({ title: t("switcher.context"), value: size })
    } else if (!isUsual(row, group, option)) {
      words.push({ title: optionTitle(group, t), value: option })
    }
  }
  return words
}

/** They in one line, with their titles or, `short`, without. */
export const optionLine = (words, short = false) =>
  words.map(({ title, value }) => (short ? value : `${title} ${value}`)).join(" · ")
