import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

import { useHostsStore } from "@/platform/hosts/hosts"
import { useLocaleStore } from "@/platform/i18n/locale"
import api from "@/platform/api/api"
import { cutOffFrom, readRefusal, toPairing } from "./refusals"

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

it("a page that shows the server's words gets readable ones", async () => {
  const adapter = async (config) => {
    const { response } = refusal("foreign_page")
    throw Object.assign(new Error("403"), { config, response: { ...response, status: 403 } })
  }
  const error = await api.post("/settings/keys", {}, { adapter }).catch((err) => err)
  expect(error.response.data.detail).toBe("The request came from another page and was refused.")
})

it("a start whose machine was lost is not called failed", async () => {
  const adapter = async (config) => {
    const data = { code: "start_cut_off", machine: "box", detail: "raw" }
    throw Object.assign(new Error("502"), { config, response: { status: 502, data } })
  }
  useLocaleStore().setLocale("de")
  const error = await api.post("/sessions/active/creature", {}, { adapter }).catch((err) => err)
  expect(error.response.data.detail).toMatch(/^Die Verbindung zu box brach ab/)
  expect(cutOffFrom(error)).toBe("box")
})

it("leaves every other error as it is", () => {
  const other = refusal("branch_conflict")
  readRefusal(other)
  expect(other.response.data.detail.message).toBe("raw")
  for (const error of [undefined, {}, { response: {} }, { response: { data: "text" } }])
    expect(() => readRefusal(error)).not.toThrow()
  expect(toPairing.go).not.toHaveBeenCalled()
})
