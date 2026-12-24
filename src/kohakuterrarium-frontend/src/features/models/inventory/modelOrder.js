/** The order of the models of one provider: a family stays together, its newest first. */

const numbers = (text) => text.split(".").map(Number)

/** `claude-opus-4-8` as its family `claude-opus`, its version `[4, 8]` and its snapshot. */
function parts(name) {
  const family = []
  const version = []
  let snapshot = 0
  let open = true // the version may still go on in the next part
  for (const part of name.toLowerCase().split("/").at(-1).split("-")) {
    const [, letters, digits] = part.match(/^([a-z]*)(\d+(?:\.\d+)*)$/) || []
    if (!digits || (version.length && (letters || !open))) {
      open = !version.length
      if (/^\d{3,}$/.test(part)) snapshot = Number(part)
      else family.push(part)
    } else if (/^\d{3,}$/.test(part)) {
      snapshot = Number(part)
    } else {
      if (letters) family.push(letters)
      version.push(...numbers(digits))
    }
  }
  return { family: family.join("-"), version, snapshot }
}

function newerFirst(a, b) {
  const length = Math.max(a.version.length, b.version.length)
  for (let i = 0; i < length; i++) {
    const difference = (b.version[i] || 0) - (a.version[i] || 0)
    if (difference) return difference
  }
  // The name without a date is the current one.
  if (!a.snapshot || !b.snapshot) return Boolean(a.snapshot) - Boolean(b.snapshot)
  return b.snapshot - a.snapshot
}

/** `models` with each family where its first model is listed; one the user saved moves no family. */
export function byFamily(models) {
  const read = models.map((model) => ({ model, ...parts(model.name) }))
  const shipped = read.filter((one) => one.model.source !== "user")
  const families = [...new Set([...shipped, ...read].map((one) => one.family))]
  const place = new Map(families.map((family, index) => [family, index]))
  return read
    .sort((a, b) => place.get(a.family) - place.get(b.family) || newerFirst(a, b))
    .map((one) => one.model)
}

/**
 * `models` as `{ front, rest }`: those a list shows at once, and those behind "more" or a search.
 * KT recommends the front ones; one that `keep` says yes to stays with them.
 */
export function fold(models, keep = () => false) {
  const front = models.filter((model) => model.front !== false || keep(model))
  if (!front.length) return { front: models, rest: [] }
  return { front, rest: models.filter((model) => !front.includes(model)) }
}
