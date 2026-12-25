/** An object that a drive carries (spec, evidence, presentation) as lines to read. */

// What only holds other things; they are said in its place.
const OPENED = ["budgets"]
// The keys whose value is one of a few that have words.
const CHOICES = { autonomy: "edit.autonomy", completion_policy: "edit.policy" }

const isObject = (value) => value !== null && typeof value === "object" && !Array.isArray(value)
const isEmpty = (value) =>
  value === null ||
  value === undefined ||
  value === "" ||
  (typeof value === "object" && !Object.keys(value).length)

/** A key nobody gave a word, such as `ticket_id`, as words. */
const readable = (key) => key.replace(/([a-z])([A-Z])/g, "$1 $2").replace(/[_-]+/g, " ")

/**
 * `[{key, label, text | lines | inner}]` for what is in `value`; empty things are left out.
 * `words` is `useDriveText()`.
 */
export function factsOf(value, words) {
  return Object.entries(value).flatMap(([key, one]) => {
    if (isEmpty(one)) return []
    if (OPENED.includes(key) && isObject(one)) return factsOf(one, words)
    const named = words.word("fact", key)
    const label = named === key ? readable(key) : named
    if (isObject(one)) return [{ key, label, inner: one }]
    if (Array.isArray(one)) return [{ key, label, lines: one.map((item) => plain(item, words)) }]
    return [{ key, label, text: said(key, one, words) }]
  })
}

function said(key, value, words) {
  if (key === "max_walltime_s") return String(Math.round(value / 6) / 10)
  if (CHOICES[key]) return words.word(CHOICES[key], value)
  return plain(value, words)
}

function plain(value, words) {
  if (typeof value === "boolean") return words.t(value ? "fact.yes" : "fact.no")
  if (value === null) return "—"
  if (Array.isArray(value)) return value.map((item) => plain(item, words)).join(", ")
  if (typeof value !== "object") return String(value)
  return factsOf(value, words)
    .map(
      ({ label, text, lines, inner }) =>
        `${label}: ${text ?? lines?.join(", ") ?? plain(inner, words)}`,
    )
    .join("; ")
}
