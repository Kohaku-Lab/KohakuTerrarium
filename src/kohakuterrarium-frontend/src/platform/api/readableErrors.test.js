import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeAll, expect, it } from "vitest"

import { RequestError, createClient } from "@/platform/api/client"
import { sayWhyRequestsFail } from "@/platform/api/readableErrors"
import { useLocaleStore } from "@/platform/i18n/locale"
import { loadLocale } from "@/platform/i18n/locales"

beforeAll(() => Promise.all(["ja", "zh-TW"].map(loadLocale)))

afterEach(() => document.documentElement.removeAttribute("lang"))

async function failure(response, code = "ERR_BAD_REQUEST") {
  const client = createClient()
  client.defaults.adapter = async () => {
    throw new RequestError("Request failed with status code 500", code, { response })
  }
  sayWhyRequestsFail(client)
  return client.get("/x").catch((error) => error)
}

it.each([
  [{ status: 409, data: { detail: "The name is taken" } }, "The name is taken"],
  [{ status: 409, data: { detail: { code: "busy", message: "It is busy" } } }, "It is busy"],
  [{ status: 422, data: { detail: [{ msg: "Field required" }] } }, "Field required"],
  [{ status: 500, data: "<html>" }, "The server answered with error 500."],
])("the message of %j is %j", async (response, text) => {
  const error = await failure(response)
  expect(error.message).toBe(text)
  expect(error.response).toBe(response)
})

it("says in the page's language that nothing answered", async () => {
  document.documentElement.lang = "zh-TW"
  expect((await failure(undefined, "ERR_NETWORK")).message).toBe(
    "連不到伺服器，請確認 KT 還在執行。",
  )
  expect((await failure(undefined, "ECONNABORTED")).message).toBe("伺服器太久沒有回應。")
})

it("says a reason in the page's language and keeps its code", async () => {
  setActivePinia(createPinia())
  useLocaleStore().setLocale("ja")
  const detail = { code: "invalid_config", message: "not valid YAML" }
  const error = await failure({ status: 400, data: { detail, said: { ja: "YAML では" } } })
  expect(error.message).toBe("YAML では")
  expect(error.response.data.detail.code).toBe("invalid_config")
})

it("leaves a cancelled request as it is", async () => {
  const error = await failure(undefined, "ERR_CANCELED")
  expect(error.message).toBe("Request failed with status code 500")
})
