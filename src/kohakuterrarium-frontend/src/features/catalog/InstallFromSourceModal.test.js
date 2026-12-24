import { flushPromises, mount } from "@vue/test-utils"
import { beforeEach, expect, it, vi } from "vitest"

const api = vi.hoisted(() => ({ install: vi.fn(), installFile: vi.fn() }))
vi.mock("@/features/catalog/store/marketplaceApi", () => ({ marketplaceAPI: api }))
vi.mock("@/platform/i18n/i18n", () => ({ useI18n: () => ({ t: (key) => key }) }))

import InstallFromSourceModal from "./InstallFromSourceModal.vue"

const stubs = {
  "el-dialog": { template: "<div><slot /><slot name='footer' /></div>" },
  "el-button": {
    emits: ["click"],
    template: "<button @click=\"$emit('click')\"><slot /></button>",
  },
  "el-input": {
    props: ["modelValue"],
    emits: ["update:modelValue", "input"],
    template:
      "<input :value='modelValue' @input=\"$emit('update:modelValue', $event.target.value); $emit('input')\" />",
  },
  "el-checkbox": true,
  InstallNotes: {
    props: ["notes"],
    template: "<p data-test='install-notes'>{{ notes.map((n) => n.text).join() }}</p>",
  },
  DirectoryPickerDialog: true,
}
const open = () => mount(InstallFromSourceModal, { props: { open: true }, global: { stubs } })
const install = async (w) => {
  await w.find("[data-control='source.install']").trigger("click")
  await flushPromises()
}

beforeEach(() => {
  api.install.mockReset().mockResolvedValue({ name: "plants", notes: [] })
  api.installFile.mockReset().mockResolvedValue({ name: "plants", notes: [] })
})

it.each([
  ["@plants", "marketplace"],
  ["https://example.com/plants", "git"],
  ["git@example.com:me/plants.git@v1", "git"],
  ["https://example.com/plants.zip", "zip"],
  ["C:/stuff/plants", "path"],
])("knows %s as %s", async (address, kind) => {
  const w = open()
  await w.find("[data-control='source.address']").setValue(address)
  expect(w.vm.$.setupState.detectedKind).toBe(kind)
})

it("sends a zip file of this device, and an address that is typed after it", async () => {
  const w = open()
  const file = new File(["x"], "plants.zip")
  const input = w.find("[data-test=source-zip-input]")
  Object.defineProperty(input.element, "files", { value: [file] })
  Object.defineProperty(input.element, "value", { value: "", writable: true })
  await input.trigger("change")
  api.installFile.mockResolvedValue({ name: "plants", notes: [{ text: "needs pots", said: {} }] })
  await install(w)
  expect(api.installFile).toHaveBeenCalledWith(file, { onNode: "_host" })
  expect(w.find("[data-test=install-notes]").text()).toBe("needs pots")

  const other = open()
  Object.defineProperty(other.find("[data-test=source-zip-input]").element, "files", {
    value: [file],
  })
  await other.find("[data-test=source-zip-input]").trigger("change")
  await other.find("[data-control='source.address']").setValue("@plants")
  await install(other)
  expect(api.install.mock.calls[0][0].spec).toBe("@plants")
  expect(api.installFile).toHaveBeenCalledTimes(1)
})
