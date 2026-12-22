import { flushPromises } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

vi.mock("@/composables/useDensity", () => ({ useDensity: () => ({ isCompact: { value: true } }) }))
vi.mock("@/utils/pageVersion/pageVersion", async (original) => ({
  ...(await original()),
  partFailed: async () => true,
}))
vi.mock("./files/FilesPage.vue", () => {
  throw new Error("404")
})

import TouchLayers from "./TouchLayers.vue"
import { mountInSession } from "@/components/session-v2/phone/phoneHost"

beforeEach(() => setActivePinia(createPinia()))

it("shows a page that cannot load as a page, with a way back", async () => {
  const { wrapper, ctx } = mountInSession(TouchLayers)
  ctx.openSide("files")
  await vi.waitFor(() =>
    expect(wrapper.find("[data-test='missing-page'] [data-test='missing-part']").exists()).toBe(
      true,
    ),
  )
  await wrapper.find("[data-test='touch-back']").trigger("click")
  await flushPromises()
  expect(ctx.side.value).toBeNull()
  expect(wrapper.find("[data-test='missing-page']").exists()).toBe(false)
})
