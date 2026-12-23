/** The request behind a picked source or behind a way out of a problem. */

const LOOPBACK = new Set(["localhost", "127.0.0.1", "[::1]"])

/** Whether the browser runs on the computer that runs KT, as far as its address says. */
export const sameComputer = (address) => {
  try {
    return LOOPBACK.has(new URL(address).hostname)
  } catch {
    return false
  }
}

/** The request for `source`; `value` is the typed key or address. */
export function requestFor(source, { value = "", same = false } = {}) {
  switch (source.kind) {
    case "key":
      return { kind: "key", key: value }
    case "address":
      return { kind: "server", base_url: value }
    case "server":
      return { kind: "server", provider: source.provider, base_url: source.base_url }
    default:
      return { kind: source.kind, provider: source.provider, same_computer: same }
  }
}

/** The next request after `action` of a problem; `value` is its answer. */
export function changed(request, action, value = "") {
  switch (action) {
    case "edit_key":
      return { ...request, kind: request.kind === "server" ? "server" : "key", key: value }
    case "edit_address":
      return { ...request, base_url: value, provider: "" }
    case "choose_model":
      return { ...request, model: value }
    case "choose_provider":
      return { ...request, provider: value }
    default:
      return request
  }
}
