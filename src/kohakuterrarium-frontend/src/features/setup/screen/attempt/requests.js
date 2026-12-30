/** The request behind a picked source or behind a way out of a problem. */

/**
 * The request for `source`; `value` is the typed key or address, `api` and `key` go with an address, and
 * `provider` with the key of a company that was chosen. */
export function requestFor(
  source,
  { value = "", api = "", key = "", provider = "", same = false } = {},
) {
  switch (source.kind) {
    case "key":
      return provider ? { kind: "key", key: value, provider } : { kind: "key", key: value }
    case "address":
      return { kind: "server", base_url: value, api, key }
    case "server":
      return { kind: "server", provider: source.provider, base_url: source.base_url }
    default:
      return { kind: source.kind, provider: source.provider, same_computer: same }
  }
}

/** Whether `request` connects what `source` stands for, and not only one of many it could. */
export function leadsTo(source, request) {
  if (["key", "address"].includes(source.kind)) return false
  const own = requestFor(source)
  // An address says which server it is, also one that was typed and has no name.
  const parts = own.base_url ? ["base_url"] : ["kind", "provider"]
  return parts.every((part) => (own[part] || "") === (request[part] || ""))
}

/**
 * The next request after `action` of a problem; `value` is its answer, `{value, api, key}`
 * for an address, and `given` the fields that the action sets.
 */
export const changed = (request, action, value = "", given = {}) => ({
  ...answered(request, action, value),
  ...given,
})

function answered(request, action, value) {
  switch (action) {
    case "edit_key":
      return { ...request, kind: request.kind === "server" ? "server" : "key", key: value }
    case "edit_address":
      // A key that the host still has belongs to the address before this one.
      return {
        ...request,
        base_url: value.value,
        api: value.api,
        key: value.key,
        provider: "",
        after: "",
      }
    case "choose_model":
      return { ...request, model: value }
    case "choose_provider":
      return { ...request, provider: value }
    default:
      return request
  }
}
