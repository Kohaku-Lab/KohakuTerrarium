import { createPinia, setActivePinia } from "pinia"
import { beforeAll, beforeEach, expect, it, vi } from "vitest"

import { useAuthStore } from "@/platform/hosts/auth"
import { useHostsStore } from "@/platform/hosts/hosts"
import { useLocaleStore } from "@/platform/i18n/locale"
import api from "@/platform/api/api"
import { readRefusal, toPairing, unansweredFrom } from "./refusals"
import { loadLocale } from "@/platform/i18n/locales"

beforeAll(() => Promise.all(["de", "ko"].map(loadLocale)))

const refusal = (error) => ({ response: { data: { detail: { error, message: "raw" } } } })

beforeEach(() => {
  setActivePinia(createPinia())
  vi.spyOn(toPairing, "go").mockReset()
})

it("a removed device goes to the pairing page, but not for another host's answer", () => {
  readRefusal(refusal("pairing_required"))
  expect(toPairing.go).toHaveBeenCalledOnce()
  vi.spyOn(useHostsStore(), "activeHostId", "get").mockReturnValue("h1")
  readRefusal(refusal("pairing_required"))
  expect(toPairing.go).toHaveBeenCalledOnce()
})

it.each([
  ["foreign_page", 403, "The request came from another page and was refused."],
  ["app_window_only", 401, "KT was started again and does not know this page any more."],
])("a page that shows the server's words gets readable ones: %s", async (code, status, words) => {
  const adapter = async (config) => {
    const { response } = refusal(code)
    throw Object.assign(new Error(`${status}`), { config, response: { ...response, status } })
  }
  const error = await api.post("/settings/keys", {}, { adapter }).catch((err) => err)
  expect(error.response.data.detail).toBe(words)
})

it("who is asked to log in sees a sentence behind the login", async () => {
  const adapter = async (config) => {
    const { response } = refusal("auth_required")
    const headers = { "x-auth-required": "user" }
    throw Object.assign(new Error("401"), {
      config,
      response: { ...response, status: 401, headers },
    })
  }
  vi.spyOn(useAuthStore(), "requestLogin").mockRejectedValue(new Error("cancelled"))
  const error = await api.get("/sessions", { adapter }).catch((err) => err)
  expect(error.response.data.detail).toBe("Log in to see this.")
})

const PROCESS = "Der Prozess, in dem die Kreaturen laufen, "
it.each([
  ["start_cut_off", "box", "Die Verbindung zu box brach ab, während diese Sitzung"],
  ["start_cut_off", "_host", `${PROCESS}endete, während diese Sitzung`],
  ["add_cut_off", "_host", `${PROCESS}endete, während diese Kreatur`],
  ["machine_lost", "_host", `${PROCESS}endete, bevor`],
  ["machine_away", "box", "box ist gerade nicht verbunden"],
  ["machine_starting", "_host", `${PROCESS}startet noch.`],
  ["start_slow", "box", "box braucht lange, um diese Sitzung zu starten."],
  ["add_slow", "box", "box braucht lange, um diese Kreatur"],
  ["machine_slow", "box", "box braucht lange für eine Antwort."],
  ["add_slow", "_host", `${PROCESS}braucht lange`],
])(
  "a request nobody answered is told in the user's language: %s, %s",
  async (code, machine, words) => {
    const adapter = async (config) => {
      const data = { code, machine, detail: "raw" }
      throw Object.assign(new Error("502"), { config, response: { status: 502, data } })
    }
    useLocaleStore().setLocale("de")
    const error = await api.post("/sessions/active/creature", {}, { adapter }).catch((err) => err)
    expect(error.response.data.detail.startsWith(words)).toBe(true)
    const { title, text } = unansweredFrom(error)
    expect(text).toBe(error.response.data.detail)
    expect(title + text).not.toMatch(/_host|machine\.|\{/)
  },
)

it("a stopped process says when it tries again", () => {
  const error = { response: { data: { code: "node_stopped", time: "14:05", detail: "raw" } } }
  readRefusal(error)
  expect(error.response.data.detail).toContain("14:05")
  expect(unansweredFrom(error)).toBeNull()
})

it("says what is wrong with a config in the page's language", () => {
  const answer = () => ({ detail: "`tools` must be a list", said: { de: "`tools` muss" } })
  const asked = (data) => ({ response: { data } })
  for (const [locale, words] of [
    ["de", "`tools` muss"],
    ["en", "`tools` must be a list"],
    ["ko", "`tools` must be a list"],
  ]) {
    useLocaleStore().setLocale(locale)
    const error = asked(answer())
    readRefusal(error)
    expect(error.response.data.detail).toBe(words)
  }
})

it("leaves every other error as it is", () => {
  const other = refusal("branch_conflict")
  readRefusal(other)
  expect(other.response.data.detail.message).toBe("raw")
  for (const error of [undefined, {}, { response: {} }, { response: { data: "text" } }])
    expect(() => readRefusal(error)).not.toThrow()
  expect(toPairing.go).not.toHaveBeenCalled()
})
