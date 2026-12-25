/** The files of a package: what is typed or opened while the server still answers. */

import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

import PackageFilesDrawer from "@/features/catalog/PackageFilesDrawer.vue"
import { registryAPI } from "@/platform/api/api"

const slots = { template: "<div><slot /></div>" }
const stubs = {
  ElDrawer: slots,
  ElButton: { template: "<button><slot /></button>" },
  ElInput: {
    props: ["modelValue"],
    emits: ["update:modelValue", "input"],
    template: `<textarea :value="modelValue" @input="$emit('update:modelValue', $event.target.value); $emit('input')" />`,
  },
  PackageNote: true,
}
const texts = { "a.md": "text of a", "b.md": "text of b" }
let page

beforeEach(async () => {
  setActivePinia(createPinia())
  vi.spyOn(registryAPI, "listFiles").mockResolvedValue(Object.keys(texts).map((path) => ({ path })))
  vi.spyOn(registryAPI, "parts").mockResolvedValue({ package: { name: "p" }, parts: [] })
  vi.spyOn(registryAPI, "readFile").mockImplementation(async (_of, path) => ({
    content: texts[path],
    sha256: `sha of ${path}`,
  }))
  page = mount(PackageFilesDrawer, { global: { stubs, components: stubs } })
  await page.setProps({ modelValue: true, packageName: "p" })
  await flushPromises()
})
afterEach(() => {
  page.unmount()
  vi.restoreAllMocks()
})

const open = (name) => page.findAll("li button")[Object.keys(texts).indexOf(name)].trigger("click")
const shown = () => page.find("textarea").element.value

it("shows the file chosen last when an earlier one answers after it", async () => {
  let late
  registryAPI.readFile.mockReturnValueOnce(new Promise((done) => (late = done)))
  await open("a.md")
  await open("b.md")
  await flushPromises()
  late({ content: texts["a.md"], sha256: "sha of a.md" })
  await flushPromises()
  expect(shown()).toBe("text of b")
})

it("keeps what was typed during a save as not saved, and saves it over that version", async () => {
  await open("a.md")
  await flushPromises()
  let answer
  const write = vi
    .spyOn(registryAPI, "writeFile")
    .mockReturnValueOnce(new Promise((done) => (answer = done)))
    .mockResolvedValue({ sha256: "third" })
  const save = () => page.findAll("button").find((button) => button.text() === "Save")
  await page.find("textarea").setValue("first")
  await save().trigger("click")
  await page.find("textarea").setValue("first and more")
  answer({ sha256: "second" })
  await flushPromises()
  expect(save().attributes("disabled")).not.toBe("true")
  await save().trigger("click")
  await flushPromises()
  expect(write).toHaveBeenLastCalledWith("p", "a.md", "first and more", "second")
})
