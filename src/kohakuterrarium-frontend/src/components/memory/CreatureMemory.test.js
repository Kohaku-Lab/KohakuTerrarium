/** A creature's memory in the page: read, edit, add, delete and undo, and a note that changed meanwhile. */

import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

vi.mock("@/utils/memoryApi", () => ({ memoryAPI: { read: vi.fn(), write: vi.fn() } }))

import CreatureMemory from "@/components/memory/CreatureMemory.vue"
import { memoryAPI } from "@/utils/memoryApi"

let kept
const note = (name, text, id, more = {}) => ({
  name,
  text,
  by: "creature",
  at: Date.now() / 1000,
  secret: "",
  after_web: false,
  change_id: id,
  ...more,
})

beforeEach(() => {
  setActivePinia(createPinia())
  kept = [note("plan", "one", "c1"), note("key", "x", "c2", { secret: "maybe", after_web: true })]
  memoryAPI.read.mockReset().mockImplementation(async () => ({ notes: kept }))
  // The server's rule: a base that is not the newest change saves nothing.
  memoryAPI.write.mockReset().mockImplementation(async (_s, _c, { name, text, base }) => {
    const now = kept.find((known) => known.name === name)
    if (now && now.change_id !== base) return { notes: kept, conflict: now }
    const others = kept.filter((known) => known !== now)
    kept = text === null ? others : [note(name, text, `${name}-new`, { by: "user" }), ...others]
    return { notes: kept, conflict: null }
  })
})

async function open(props = {}) {
  const page = mount(CreatureMemory, { props: { session: "g", creature: "ada", ...props } })
  await flushPromises()
  return page
}
const row = (page, name) => page.find(`[data-note="${name}"]`)

it("shows who wrote a note, a possible key and text from the web", async () => {
  const page = await open()
  expect(memoryAPI.read).toHaveBeenCalledWith("g", "ada")
  expect(row(page, "plan").text()).toContain("one")
  expect(row(page, "plan").find('[data-test="memory-secret"]').exists()).toBe(false)
  expect(row(page, "key").find('[data-test="memory-secret"]').attributes("title")).toContain("key")
  expect(row(page, "key").find('[data-test="memory-web"]').exists()).toBe(true)
})

it("reads again when the memory may have changed, and another creature's", async () => {
  const page = await open()
  kept = [note("found", "42", "c3", { by: "subagent:explore" })]
  await page.setProps({ revision: 1 })
  await flushPromises()
  expect(page.text()).toContain("sub-agent explore")
  expect(row(page, "plan").exists()).toBe(false)
  await page.setProps({ creature: "bob" })
  expect(memoryAPI.read).toHaveBeenLastCalledWith("g", "bob")
})

it("shows both texts when a note changed during the edit, and saves over it only when asked", async () => {
  const page = await open()
  await row(page, "plan").find('[data-test="memory-edit"]').trigger("click")
  await row(page, "plan").find("textarea").setValue("mine")
  kept = [note("plan", "theirs", "c9"), kept[1]]
  await page.setProps({ revision: 1 })
  await flushPromises()
  expect(row(page, "plan").find("textarea").element.value).toBe("mine")

  await row(page, "plan").find('[data-test="memory-save"]').trigger("click")
  await flushPromises()
  const conflict = row(page, "plan").find('[data-test="memory-conflict"]')
  expect(conflict.text()).toContain("theirs")
  expect(row(page, "plan").find("textarea").element.value).toBe("mine")

  await conflict.findAll("button")[1].trigger("click")
  await flushPromises()
  expect(kept[0].text).toBe("mine")
  expect(row(page, "plan").find("textarea").exists()).toBe(false)
})

it("adds a note, but not over one that has the name", async () => {
  const page = await open()
  await page.find('[data-test="memory-add"]').trigger("click")
  const form = page.find('[data-test="memory-new"]')
  await form.find("input").setValue(" plan ")
  await form.find("textarea").setValue("two")
  await form.trigger("submit")
  await flushPromises()
  expect(form.find('[data-test="memory-conflict"]').text()).toContain("one")
  expect(kept[0].text).toBe("one")

  await form.find("input").setValue("todo")
  await form.trigger("submit")
  await flushPromises()
  expect(kept[0]).toMatchObject({ name: "todo", text: "two" })
  expect(page.find('[data-test="memory-new"]').exists()).toBe(false)
})

it("deletes at once and brings the note back on undo", async () => {
  const page = await open()
  await row(page, "plan").find('[data-test="memory-delete"]').trigger("click")
  await flushPromises()
  expect(row(page, "plan").exists()).toBe(false)
  await page.find('[data-test="memory-deleted"] button').trigger("click")
  await flushPromises()
  expect(row(page, "plan").text()).toContain("one")
  expect(page.find('[data-test="memory-deleted"]').exists()).toBe(false)
})

it("keeps what the user typed when saving fails", async () => {
  const page = await open()
  await row(page, "plan").find('[data-test="memory-edit"]').trigger("click")
  await row(page, "plan").find("textarea").setValue("mine")
  memoryAPI.write.mockRejectedValueOnce({ response: { data: { detail: "machine is away" } } })
  await row(page, "plan").find('[data-test="memory-save"]').trigger("click")
  await flushPromises()
  expect(page.find('[role="alert"]').text()).toBe("machine is away")
  expect(row(page, "plan").find("textarea").element.value).toBe("mine")
})
