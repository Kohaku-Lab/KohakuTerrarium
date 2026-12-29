/** The parts of a selector `provider/name[@group=option,…]`, and the row of the inventory it names. */

export const providerOf = (m) => m?.provider || m?.login_provider || "unknown"

/** {provider, name, selections} of a selector; bare names have no provider. */
export function parseSelector(value) {
  const raw = String(value || "")
  if (!raw) return { provider: "", name: "", selections: {} }
  const [base, variations] = raw.split("@", 2)
  let provider = ""
  let name = base.trim()
  const slash = name.indexOf("/")
  if (slash >= 0) {
    provider = name.slice(0, slash).trim()
    name = name.slice(slash + 1).trim()
  }
  const selections = {}
  for (const part of (variations || "").split(",")) {
    const [group, option] = part.split("=", 2)
    if (group?.trim() && option?.trim()) selections[group.trim()] = option.trim()
  }
  return { provider, name, selections }
}

/** The inventory entry of that very provider and name; a bare name takes the first of its name. */
export function exactEntry(models, selector) {
  const { provider, name } = parseSelector(selector)
  const named = (m) => m.name === name && (!provider || providerOf(m) === provider)
  return (name && (models || []).find(named)) || null
}

/** The inventory entry `selector` names: exact provider/name, else a bare-name or model-id match. */
export function findEntry(models, selector) {
  const { provider, name } = parseSelector(selector)
  if (!name) return null
  const list = models || []
  return (
    (provider && list.find((m) => providerOf(m) === provider && m.name === name)) ||
    list.find((m) => m.name === name) ||
    list.find((m) => m.model === name) ||
    null
  )
}
