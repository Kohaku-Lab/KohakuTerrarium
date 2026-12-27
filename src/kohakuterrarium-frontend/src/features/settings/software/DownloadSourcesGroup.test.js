import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

const api = vi.hoisted(() => ({ getDownloads: vi.fn(), saveDownloads: vi.fn() }))
vi.mock("@/platform/api/api", () => ({ settingsAPI: api }))

import DownloadSourcesGroup from "./DownloadSourcesGroup.vue"

const ElInput = {
  props: ["modelValue"],
  emits: ["update:modelValue", "change"],
  template: `<textarea :value="modelValue" />`,
}
const TOLD = { kind: "automatic", own: {}, from_environment: "", now: {} }

beforeEach(() => {
  vi.resetAllMocks()
  setActivePinia(createPinia())
})

it("stores the choice and every line, and tells what this network and the variable say", async () => {
  api.getDownloads.mockResolvedValue({
    ...TOLD,
    from_environment: "china",
    now: { libraries: "mirror.example" },
  })
  const wrapper = mount(DownloadSourcesGroup, { global: { stubs: { ElInput } } })
  await flushPromises()
  expect(wrapper.find('[data-test="download-now"]').text()).toContain("mirror.example")
  expect(wrapper.find('[data-test="download-above"]').text()).toContain("china")

  api.saveDownloads.mockResolvedValue({ ...TOLD, kind: "china" })
  await wrapper.find('[data-test="download-kind-china"]').trigger("click")
  await flushPromises()
  expect(api.saveDownloads).toHaveBeenCalledWith({ kind: "china" })
  expect(wrapper.find('[data-test="download-kind-china"]').attributes("aria-pressed")).toBe("true")

  const own = { "https://a.example/": "https://b.example/" }
  api.saveDownloads.mockResolvedValue({ ...TOLD, own })
  const field = wrapper.findComponent(ElInput)
  field.vm.$emit("change", "https://a.example/=https://b.example/\n")
  await flushPromises()
  expect(api.saveDownloads.mock.calls[1][0].own[0]).toBe("https://a.example/=https://b.example/")
  expect(field.props("modelValue")).toBe("https://a.example/=https://b.example/")
})

it("shows nothing for a server that does not know the setting", async () => {
  api.getDownloads.mockRejectedValue(new Error("404"))
  const wrapper = mount(DownloadSourcesGroup, { global: { stubs: { ElInput } } })
  await flushPromises()
  expect(wrapper.find('[data-place="downloads"]').exists()).toBe(false)
})
