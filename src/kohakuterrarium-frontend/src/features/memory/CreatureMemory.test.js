/** A creature's memory in the page: read, edit, add, delete and undo, and a note that changed meanwhile. */

import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

vi.mock("@/features/memory/store/memoryApi", () => ({
  memoryAPI: { read: vi.fn(), write: vi.fn(), takeOver: vi.fn(), earlier: vi.fn() },
}))

import CreatureMemory from "@/features/memory/CreatureMemory.vue"
import { memoryAPI } from "@/features/memory/store/memoryApi"

let kept
let team
const project = { kind: "project", name: "kt", path: "C:/kt/memory/projects/kt-1" }
const note = (name, text, id, more = {}) => ({
  name,
  text,
  by: "creature",
  at: Date.now() / 1000,
  secret: "",
  after_web: false,
  change_id: id,
  where: "session",
  ...more,
})

beforeEach(() => {
  setActivePinia(createPinia())
  kept = [note("plan", "one", "c1"), note("key", "x", "c2", { secret: "maybe", after_web: true })]
  memoryAPI.read.mockReset().mockImplementation(async () => ({ notes: kept, kept: project, team }))
  team = false
  // The server's rule: a base that is not the newest change saves nothing.
  memoryAPI.write.mockReset().mockImplementation(async (_s, _c, { name, text, base, where }) => {
    const own = kept.find(
      (known) =>
        known.name === name && [known.where, where].includes("session") && known.change_id === base,
    )
    const now = kept.find((known) => known.name === name && known.where === where)
    if (now && now.change_id !== base) return { notes: kept, kept: project, team, conflict: now }
    const others = kept.filter((known) => known !== now && known !== own)
    kept =
      text === null ? others : [note(name, text, `${name}-new`, { by: "user", where }), ...others]
    return { notes: kept, kept: project, team, conflict: null }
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

it("says while its machine is away what is missing, and keeps what cannot be saved", async () => {
  const page = await open({ away: "desk" })
  expect(page.find('[data-test="memory-away"]').text()).toContain("desk")
  memoryAPI.write.mockRejectedValueOnce({ response: { data: { detail: "404" } } })
  await row(page, "plan").find('[data-test="memory-edit"]').trigger("click")
  await row(page, "plan").find("textarea").setValue("two")
  await row(page, "plan").find('[data-test="memory-save"]').trigger("click")
  await flushPromises()
  expect(page.find('[role="alert"]').text()).toContain("desk")
  expect(row(page, "plan").find("textarea").element.value).toBe("two")

  kept = [note("found", "42", "c3")]
  await page.setProps({ away: "" })
  await flushPromises()
  expect(page.find('[data-test="memory-away"]').exists()).toBe(false)
  expect(row(page, "found").exists()).toBe(true)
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

it("says so when the user changed the note in another window", async () => {
  const page = await open()
  await row(page, "plan").find('[data-test="memory-edit"]').trigger("click")
  await row(page, "plan").find("textarea").setValue("mine")
  kept = [note("plan", "elsewhere", "c9", { by: "user" })]
  await row(page, "plan").find('[data-test="memory-save"]').trigger("click")
  await flushPromises()
  expect(row(page, "plan").find('[data-test="memory-conflict"]').text()).toContain(
    "in another window",
  )
})

it("keeps a note for later sessions, under its own heading", async () => {
  const page = await open()
  expect(page.find('[data-test="memory-kept"]').exists()).toBe(false)
  await row(page, "plan").find('[data-test="memory-keep"]').trigger("click")
  await flushPromises()
  expect(memoryAPI.write).toHaveBeenLastCalledWith("g", "ada", {
    name: "plan",
    text: "one",
    base: "c1",
    where: "kept",
  })
  expect(page.find('[data-test="memory-kept"]').text()).toContain("kt")
  expect(page.find('[data-test="memory-files"]').text()).toContain(project.path)
  expect(row(page, "plan").attributes("data-where")).toBe("kept")
  expect(row(page, "plan").find('[data-test="memory-keep"]').exists()).toBe(false)

  await row(page, "plan").find('[data-test="memory-delete"]').trigger("click")
  await flushPromises()
  await page.find('[data-test="memory-deleted"] button').trigger("click")
  await flushPromises()
  expect(row(page, "plan").attributes("data-where")).toBe("kept")

  // And back into this session alone.
  await row(page, "plan").find('[data-test="memory-here"]').trigger("click")
  await flushPromises()
  expect(kept.filter((known) => known.name === "plan")).toMatchObject([
    { text: "one", where: "session" },
  ])
  expect(row(page, "plan").find('[data-test="memory-here"]').exists()).toBe(false)

  await page.find('[data-test="memory-moved"] button').trigger("click")
  await flushPromises()
  expect(row(page, "plan").attributes("data-where")).toBe("kept")
})

it("names the moves of a note in words to a finger, which sees no titles", async () => {
  vi.stubGlobal("matchMedia", (query) => ({ matches: query === "(pointer: coarse)" }))
  const page = await open()
  vi.unstubAllGlobals()
  const keep = row(page, "plan").find('[data-test="memory-keep"]')
  expect(keep.text()).not.toBe("")
  await keep.trigger("click")
  await flushPromises()
  expect(row(page, "plan").attributes("data-where")).toBe("kept")
})

it("shares a note with the team only while there is one", async () => {
  const page = await open()
  expect(page.find('[data-test="memory-share"]').exists()).toBe(false)
  await page.find('[data-test="memory-add"]').trigger("click")
  expect(page.find('[data-test="memory-for-team"]').exists()).toBe(false)

  team = true
  await page.setProps({ revision: 1 })
  await flushPromises()
  const form = page.find('[data-test="memory-new"]')
  await form.find('input:not([type="radio"])').setValue("api")
  await form.find("textarea").setValue("v1")
  await form.find('[data-test="memory-for-team"]').setValue()
  await form.trigger("submit")
  await flushPromises()
  expect(kept[0]).toMatchObject({ name: "api", where: "team" })

  await row(page, "plan").find('[data-test="memory-share"]').trigger("click")
  await flushPromises()
  expect(memoryAPI.write).toHaveBeenLastCalledWith("g", "ada", {
    name: "plan",
    text: "one",
    base: "c1",
    where: "team",
  })
  expect(page.find('[data-test="memory-team"]').exists()).toBe(true)
  expect(row(page, "plan").attributes("data-where")).toBe("team")
  expect(row(page, "plan").find('[data-test="memory-share"]').exists()).toBe(false)
  expect(row(page, "plan").find('[data-test="memory-keep"]').exists()).toBe(true)

  // Alone again: the notes stay to be read and changed.
  team = false
  await page.setProps({ revision: 2 })
  await flushPromises()
  expect(row(page, "plan").find('[data-test="memory-edit"]').exists()).toBe(true)
  expect(row(page, "key").find('[data-test="memory-share"]').exists()).toBe(false)
})

it("keeps over a kept note of that name only when asked", async () => {
  kept.push(note("plan", "older", "k1", { where: "kept" }))
  const page = await open()
  const own = () => page.find('[data-note="plan"][data-where="session"]')
  expect(page.find('[data-test="memory-here"]').exists()).toBe(false)
  await own().find('[data-test="memory-keep"]').trigger("click")
  await flushPromises()
  const conflict = own().find('[data-test="memory-conflict"]')
  expect(conflict.text()).toContain("already exists")
  expect(conflict.text()).toContain("older")
  await conflict.findAll("button")[1].trigger("click")
  await flushPromises()
  expect(memoryAPI.write).toHaveBeenLastCalledWith("g", "ada", {
    name: "plan",
    text: "one",
    base: "k1",
    where: "kept",
  })
  expect(kept.find((known) => known.where === "kept").text).toBe("one")
})

it("adds a note for later sessions when asked, and offers it only where notes can be kept", async () => {
  const page = await open()
  await page.find('[data-test="memory-add"]').trigger("click")
  const form = page.find('[data-test="memory-new"]')
  await form.find('input:not([type="radio"])').setValue("rule")
  await form.find("textarea").setValue("two")
  await form.find('[data-test="memory-for-kept"]').setValue()
  await form.trigger("submit")
  await flushPromises()
  expect(kept[0]).toMatchObject({ name: "rule", where: "kept" })

  memoryAPI.read.mockImplementation(async () => ({ notes: kept, kept: null }))
  await page.setProps({ revision: 7 })
  await flushPromises()
  expect(page.find('[data-test="memory-keep"]').exists()).toBe(false)
  await page.find('[data-test="memory-add"]').trigger("click")
  expect(page.find('[type="radio"]').exists()).toBe(false)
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

it("finds a note among many by words of its name or text", async () => {
  expect((await open()).find('[data-test="memory-find"]').exists()).toBe(false)
  kept = Array.from({ length: 9 }, (_, i) => note(`bug-${i}`, `fixed in part ${i}`, `c${i}`))
  const page = await open()
  const field = page.find('[data-test="memory-find"]')
  await field.setValue("PART bug-7")
  expect(page.findAll("[data-note]").map((one) => one.attributes("data-note"))).toEqual(["bug-7"])
  await field.setValue("nowhere")
  expect(page.findAll("[data-note]")).toHaveLength(0)
  expect(page.find('[role="status"]').exists()).toBe(true)
  await field.setValue("")
  expect(page.findAll("[data-note]")).toHaveLength(9)
})

it("offers the notes of the project under its former name, and names unread files", async () => {
  kept = []
  const former = [{ name: "otter", folder: "C:/otter", notes: 53 }]
  memoryAPI.read.mockResolvedValue({ notes: [], kept: { ...project, former }, team })
  const theirs = [note("deploy", "to Fly", "k1", { where: "kept" })]
  const now = { ...project, former: [], unread: ["photo.md"] }
  memoryAPI.takeOver.mockResolvedValue({ notes: theirs, kept: now, team })
  const page = await open()
  expect(page.find('[data-test="memory-former"]').text()).toContain("53")
  await page.find('[data-test="memory-take-over"]').trigger("click")
  await flushPromises()
  expect(memoryAPI.takeOver).toHaveBeenCalledWith("g", "ada", "C:/otter")
  expect(row(page, "deploy").text()).toContain("to Fly")
  expect(page.find('[data-test="memory-former"]').exists()).toBe(false)
  expect(page.find('[data-test="memory-unread"]').text()).toContain("photo.md")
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

it("carries neither a half-written note nor its failure to another creature", async () => {
  const page = await open()
  let fail
  memoryAPI.write.mockReturnValue(new Promise((_done, reject) => (fail = reject)))
  await row(page, "plan").find('[data-test="memory-edit"]').trigger("click")
  await row(page, "plan").find("textarea").setValue("for ada")
  await row(page, "plan").find('[data-test="memory-save"]').trigger("click")
  await page.setProps({ creature: "bob" })
  fail(new Error("no room"))
  await flushPromises()
  expect(row(page, "plan").text()).toContain("one")
  expect(row(page, "plan").find("textarea").exists()).toBe(false)
  expect(page.find('[role="alert"]').exists()).toBe(false)
})

it("shows what a note said before, brings a deleted one back, and names what is out of date", async () => {
  const lost = { name: "deploy", where: "kept", by: "creature:bob", at: 1 }
  const texts = {
    plan: [note("plan", "one\nand two", "c0")],
    deploy: [note("deploy", "push", "d0")],
  }
  kept[0].earlier = true
  memoryAPI.read.mockImplementation(async () => ({
    notes: kept,
    gone: [lost],
    kept: project,
    team,
  }))
  memoryAPI.earlier.mockReset().mockImplementation(async (_s, _c, name) => texts[name])
  const page = await open()
  expect(row(page, "key").find('[data-test="memory-earlier"]').exists()).toBe(false)
  await row(page, "plan").find('[data-test="memory-earlier"]').trigger("click")
  await flushPromises()
  expect(
    row(page, "plan")
      .findAll("[data-gone]")
      .map((line) => line.text()),
  ).toEqual(["and two"])

  const left = [{ words: "one", name: "key", where: "session" }]
  const save = memoryAPI.write.getMockImplementation()
  memoryAPI.write.mockImplementationOnce(async (...args) => ({
    ...(await save(...args)),
    stale: left,
  }))
  await row(page, "plan").find('[data-test="memory-take-back"]').trigger("click")
  await flushPromises()
  expect(kept[0].text).toBe("one\nand two")
  await page.find('[data-test="memory-stale"] button').trigger("click")
  await flushPromises()
  expect(row(page, "key").find("textarea").element.value).toBe("x")

  await page.setProps({ revision: 5 })
  await flushPromises()
  await page.find('[data-test="memory-gone"]').trigger("click")
  await page.find('[data-test="memory-gone-show"]').trigger("click")
  await flushPromises()
  expect(page.find('[data-gone-note="deploy"]').text()).toContain("bob")
  await page.find('[data-gone-note="deploy"] [data-test="memory-take-back"]').trigger("click")
  await flushPromises()
  expect(kept[0]).toMatchObject({ name: "deploy", text: "push", where: "kept" })
})
