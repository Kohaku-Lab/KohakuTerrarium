/**
 * What a model is called on the screen: its own name, and `provider/name` only when another
 * provider that can be used has a model of the same name. Variations stay behind it.
 */
export function modelName(selector, models) {
  const text = String(selector || "")
  const at = text.indexOf("@")
  const base = at < 0 ? text : text.slice(0, at)
  const slash = base.indexOf("/")
  if (slash < 0) return text
  const provider = base.slice(0, slash)
  const name = base.slice(slash + 1)
  const another = (models || []).some((model) => {
    const theirs = model.provider || model.login_provider || ""
    return model.name === name && theirs !== provider && model.available !== false
  })
  return another ? text : text.slice(slash + 1)
}

/** Model name without provider prefix or `@variation` suffix. */
export function bareModelName(id) {
  const base = String(id || "").split("@", 1)[0]
  const slash = base.indexOf("/")
  return slash >= 0 ? base.slice(slash + 1) : base
}
