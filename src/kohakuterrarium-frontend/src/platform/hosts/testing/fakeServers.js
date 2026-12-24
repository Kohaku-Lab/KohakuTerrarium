import { vi } from "vitest"

/** Capabilities as a server without any login gives them. */
export const OPEN = {
  host_token: { enabled: false, loopback_bypass: true },
  admin_token: { enabled: false },
  multi_user: { enabled: false, mode: "off", registration: "admin_only" },
}

const json = (status, body) => ({ ok: status < 400, status, json: async () => body })

/**
 * Stub `fetch` with servers by address, "" being the page's own. A server is
 * `{ token, admin, accounts, firstAdmin, users, name, old, pages, reply }`: `users` maps a login
 * token (or "cookie") to a user, `old` leaves out `/api/auth/host`, `pages` is
 * `{ code, key, answer }` of a server that knows no page without `key`, and `reply`
 * answers everything itself. An address that is not listed does not answer.
 */
export function stubServers(servers) {
  const fetch = vi.fn(async (url, { headers = {}, body } = {}) => {
    const base = Object.keys(servers)
      .filter((address) => url.startsWith(`${address}/api/`))
      .sort((a, b) => b.length - a.length)[0]
    if (base === undefined) throw new TypeError("Failed to fetch")
    const server = servers[base]
    if (server.reply) return server.reply(url)
    if (server.pages && headers["X-KT-Page-Key"] !== server.pages.key) {
      const sent = JSON.parse(body || "{}")
      if (url.endsWith("/pages/start"))
        return sent.code === server.pages.code
          ? json(200, { ticket: "t1", number: "4821" })
          : json(401, { error: "code_not_valid" })
      if (url.endsWith("/pages/wait")) {
        const state = sent.ticket === "t1" ? server.pages.answer : "gone"
        return json(200, { state, ...(state === "allowed" && { key: server.pages.key }) })
      }
      return json(403, { detail: { error: "page_not_allowed", message: "unknown" } })
    }
    const mode = server.accounts || "off"
    if (url.endsWith("/capabilities"))
      return json(200, {
        auth: {
          host_token: { enabled: Boolean(server.token), loopback_bypass: false },
          admin_token: { enabled: Boolean(server.admin) },
          multi_user: { enabled: mode !== "off", mode, registration: "open" },
          ...(server.ownHome && { own_home: true }),
        },
      })
    if (server.token && headers["X-KT-Host-Token"] !== server.token)
      return json(401, { error: "unauthorized", detail: "host token required" })
    const bearer = (headers.Authorization || "").replace("Bearer ", "")
    const user = server.users?.[bearer || (base ? "" : "cookie")] || null
    if (url.endsWith("/me")) return user ? json(200, user) : json(401, {})
    if (server.old) return json(404, {})
    const sent = headers["X-Admin-Token"]
    const admin = sent === server.admin ? "valid" : sent ? "wrong" : "missing"
    return json(200, {
      name: server.name || "",
      version: "3.0.0",
      admin_token: server.admin ? admin : "off",
      user,
      ...(server.firstAdmin && { first_admin: server.firstAdmin }),
    })
  })
  vi.stubGlobal("fetch", fetch)
  return fetch
}
