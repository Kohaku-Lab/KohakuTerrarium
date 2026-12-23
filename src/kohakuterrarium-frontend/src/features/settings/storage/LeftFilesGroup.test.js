import { flushPromises, mount } from "@vue/test-utils"
import { ElMessageBox } from "element-plus"
import { createPinia, setActivePinia } from "pinia"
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
const show = async () => {
  const wrapper = mount(LeftFilesGroup)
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
  api.get.mockImplementation(async () => ({ data: listOf(...server) }))
  api.post.mockImplementation(async (_url, { ids }) => {
    server = server.filter((item) => !ids.includes(item.id))
    return { data: { ...listOf(...server), kept: [] } }
  })
})

it("deletes the files of one session, then of all that are listed, and only after a yes", async () => {
  const wrapper = await show()
  await press(wrapper, "left-list")
  expect(wrapper.findAll('[data-test="left-item"]')).toHaveLength(3)

  const asked = vi.spyOn(ElMessageBox, "confirm").mockRejectedValueOnce("cancel")
  await press(wrapper, "left-all")
  expect(server).toHaveLength(3)

  asked.mockResolvedValue("confirm")
  await press(wrapper, "left-one", 1)
  expect(server.map((item) => item.id)).toEqual(["0/one", "0/three"])

  // One that came meanwhile is not in the list the user said yes to.
  server.push(row("0/new"))
  await press(wrapper, "left-all")
  expect(server.map((item) => item.id)).toEqual(["0/new"])
  expect(wrapper.findAll('[data-test="left-item"]')).toHaveLength(1)
})
