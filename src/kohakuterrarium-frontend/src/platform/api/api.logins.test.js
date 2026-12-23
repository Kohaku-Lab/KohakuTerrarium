import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

import { useAuthStore } from "@/platform/hosts/auth"
import { useHostsStore } from "@/platform/hosts/hosts"
import api from "@/platform/api/api"

const adapter = api.defaults.adapter
let sent

beforeEach(() => {
  localStorage.clear()
  setActivePinia(createPinia())
  sent = []
})
afterEach(() => (api.defaults.adapter = adapter))

/** Answer each request by `status(config)`; a refusal names the login it wants. */
function answer(status) {
  api.defaults.adapter = async (config) => {
    sent.push({ url: config.url, token: config.headers["X-KT-Host-Token"] })
    const [code, wants] = status(config)
    const response = { status: code, data: {}, headers: { "x-auth-required": wants }, config }
    if (code >= 400) throw Object.assign(new Error(code), { response, config })
    return response
  }
}

it("sends the tokens saved for the page's own server to it by relative addresses", async () => {
  useHostsStore().updateHost(null, { token: "t" })
  answer(() => [200])
  await api.get("/configs/x")
  expect(sent).toEqual([{ url: "/api/configs/x", token: "t" }])
})

it("waits for the host token and sends the refused request again with it, once", async () => {
  answer((config) => (config.headers["X-KT-Host-Token"] === "t" ? [200] : [401, "host"]))
  const asked = api.get("/configs/x")
  await vi.waitFor(() => expect(useAuthStore().gate).toBe("token"))
  useHostsStore().updateHost(null, { token: "t" })
  useAuthStore()._setStatus("_same_origin", "ok")
  expect((await asked).status).toBe(200)
  expect(sent).toEqual([
    { url: "/api/configs/x", token: undefined },
    { url: "/api/configs/x", token: "t" },
  ])

  answer(() => [401, "host"])
  sent = []
  const refused = api.get("/configs/x")
  await vi.waitFor(() => expect(useAuthStore().pendingHostPrompt).not.toBeNull())
  useAuthStore()._setStatus("_same_origin", "ok")
  await expect(refused).rejects.toThrow("401")
  expect(sent).toHaveLength(2)
})

it("sends the key of an allowed page only to its server, and asks when that forgot it", async () => {
  const hosts = useHostsStore()
  hosts.setActive(hosts.addHost({ name: "Far", url: "http://far", pageKey: "k" }))
  const seen = []
  api.defaults.adapter = async (config) => {
    seen.push([config.url, config.headers["X-KT-Page-Key"]])
    const data = { detail: { error: "page_not_allowed", message: "unknown" } }
    const response = { status: 403, data, headers: {}, config }
    throw Object.assign(new Error("403"), { response, config })
  }
  const refused = await api.get("/configs/x").catch((error) => error)
  expect(refused.response.data.detail).toContain(window.location.origin)
  expect(useAuthStore().gate).toBe("page")
  hosts.setActive(null)
  await api.get("/configs/x").catch(() => {})
  expect(seen.map(([, key]) => key)).toEqual(["k", undefined])
})
