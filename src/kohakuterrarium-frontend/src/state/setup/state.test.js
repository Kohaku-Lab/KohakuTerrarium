import { flushPromises } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

import { ownerView, source } from "@/features/setup/testing"

const api = vi.hoisted(() => ({ view: vi.fn() }))
vi.mock("@/state/setup/setupApi", () => ({ setupAPI: api }))

import { keepView, loadSetup, setup } from "./state"
import { useLocaleStore } from "@/platform/i18n/locale"

beforeEach(() => {
  setActivePinia(createPinia())
  vi.clearAllMocks()
  setup.view = null
})

it("shares one request, but does not answer a new language with the old one", async () => {
  const answers = []
  api.view.mockImplementation(() => new Promise((resolve) => answers.push(resolve)))
  loadSetup()
  loadSetup()
  expect(answers).toHaveLength(1)
  useLocaleStore().locale = "ja"
  loadSetup()
  expect(answers).toHaveLength(2)
  answers[1](ownerView({ model: "new" }))
  await flushPromises()
  answers[0](ownerView({ model: "old" }))
  await flushPromises()
  expect(setup.view.model).toBe("new")
})

it("keeps what the search found when an answer from before it arrives", () => {
  keepView(ownerView({ searched: true, found: [source("env")] }))
  keepView(ownerView({ searched: false, found: [], other: [] }))
  expect(setup.view.found).toHaveLength(1)
  keepView({ audience: "guest", reason: "not_ready", needed: true })
  expect(setup.view.found).toBeUndefined()
})
