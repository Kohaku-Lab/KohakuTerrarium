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
