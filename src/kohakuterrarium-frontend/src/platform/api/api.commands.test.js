import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it } from "vitest"

import api, { terrariumAPI } from "@/platform/api/api"
import { useLocaleStore } from "@/platform/i18n/locale"

const originalAdapter = api.defaults.adapter

beforeEach(() => setActivePinia(createPinia()))
afterEach(() => {
  api.defaults.adapter = originalAdapter
})

it("asks for the answer to a command in the language of the page, with the line that was typed", async () => {
  const requests = []
  api.defaults.adapter = async (config) => {
    requests.push({ url: config.url, body: JSON.parse(config.data) })
    return { data: { output: "ok" }, status: 200, statusText: "OK", headers: {}, config }
  }
  useLocaleStore().$patch({ locale: "zh-TW" })

  await expect(
    terrariumAPI.executeCreatureCommand("s1", "ann", "clear", "--force", "/clear"),
  ).resolves.toEqual({
    output: "ok",
  })

  expect(requests).toEqual([
    {
      url: "/api/sessions/s1/creatures/ann/command",
      body: { command: "clear", args: "--force", language: "zh-TW", typed: "/clear" },
    },
  ])
})
