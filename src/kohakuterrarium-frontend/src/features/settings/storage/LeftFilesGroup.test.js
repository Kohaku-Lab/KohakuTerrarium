import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { ElButton, ElMessage, ElMessageBox } from "element-plus"
import { beforeEach, expect, it, vi } from "vitest"

const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }))
vi.mock("@/platform/api/api", () => ({ default: api }))

import LeftFilesGroup from "./LeftFilesGroup.vue"

const row = (id, more = {}) => ({
  id,
  kind: "deleted_session",
  name: id,
  title: "",
  files: 1,
  bytes: 10,
  last_changed: 1,
  maybe_shown: false,
  samples: [],
  ...more,
})
const listOf = (...items) => ({ items, files: items.length, bytes: 10 * items.length })
let server
let old
const oldList = () => ({ items: old, bytes: 10 * old.length })
const show = async () => {
  const wrapper = mount(LeftFilesGroup, { global: { components: { ElButton } } })
  await flushPromises()
  return wrapper
}
const press = async (wrapper, name, at = 0) => {
  await wrapper.findAll(`[data-test="${name}"]`)[at].trigger("click")
  await flushPromises()
}

beforeEach(() => {
  vi.restoreAllMocks()
  setActivePinia(createPinia())
  server = [row("0/one"), row("0/two"), row("0/three")]
  old = []
  api.get.mockImplementation(async (url) => ({
    data: url.endsWith("old-files") ? oldList() : listOf(...server),
  }))
  api.post.mockImplementation(async (url, { ids }) => {
    if (url.includes("old-files")) {
      const kept = old.filter((item) => ids.includes(item.id) && item.reason)
      old = old.filter((item) => !ids.includes(item.id) || item.reason)
      return { data: { ...oldList(), kept } }
    }
    server = server.filter((item) => !ids.includes(item.id))
    return { data: { ...listOf(...server), kept: [] } }
  })
})

const deletable = (wrapper) =>
  wrapper.findAll('[data-test="stored-one"]').map((button) => !button.element.disabled)

it("deletes one session's files at once and in place, and asks before all of them", async () => {
  const question = vi.spyOn(ElMessageBox, "confirm").mockResolvedValue("confirm")
  const wrapper = await show()
  expect(wrapper.find('[data-test="stored-all"]').exists()).toBe(false)
  await press(wrapper, "stored-list")
  expect(wrapper.findAll('[data-test="stored-item"]')).toHaveLength(3)

  await press(wrapper, "stored-one", 1)
  expect(server.map((item) => item.id)).toEqual(["0/one", "0/three"])
  // The next row does not come under the pointer: a second click deletes nothing.
  expect(deletable(wrapper)).toEqual([true, false, true])
  await press(wrapper, "stored-one", 1)
  expect(server.map((item) => item.id)).toEqual(["0/one", "0/three"])
  expect(question).not.toHaveBeenCalled()
  await press(wrapper, "stored-list")
  await press(wrapper, "stored-list")
  expect(deletable(wrapper)).toEqual([true, true])

  // One that came meanwhile is not in the list the user saw.
  server.push(row("0/new"))
  question.mockRejectedValueOnce("cancel")
  await press(wrapper, "stored-all")
  expect(server).toHaveLength(3)
  await press(wrapper, "stored-all")
  expect(server.map((item) => item.id)).toEqual(["0/new"])
  expect(wrapper.findAll('[data-test="stored-item"]')).toHaveLength(1)
})

it("shows old files of upgraded sessions while there are any, and says which stay", async () => {
  server = []
  const wrapper = await show()
  expect(wrapper.find('[data-test="stored-list"]').exists()).toBe(false)

  const [one, used] = ["one", "used"].map((name) => ({
    id: name,
    name,
    title: "",
    bytes: 10,
    last_active: "",
  }))
  old = [one, { ...used, reason: "in_use" }]
  const again = await show()
  await press(again, "stored-list")
  const warn = vi.spyOn(ElMessage, "warning").mockReturnValue({})
  await press(again, "stored-one", 0)
  expect(old.map((item) => item.id)).toEqual(["used"])
  expect(warn).not.toHaveBeenCalled()

  expect(deletable(again)).toEqual([false, true])
  await press(again, "stored-one", 1)
  expect(deletable(again)).toEqual([false, true])
  expect(warn).toHaveBeenCalledTimes(1)
  old = []
  await press(again, "stored-one", 1)
  expect(deletable(again)).toEqual([false, false])
})
