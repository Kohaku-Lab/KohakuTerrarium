import { DOMWrapper, flushPromises, mount } from "@vue/test-utils"
import ElementPlus, { ElMessageBox } from "element-plus"
import { createPinia, setActivePinia } from "pinia"
import { afterAll, afterEach, beforeAll, beforeEach, expect, it, vi } from "vitest"

const { gems, files, book } = vi.hoisted(() => ({
  gems: {},
  book: {},
  files: { readBlob: vi.fn(async () => "x") },
}))
vi.mock("@/state/gems/api", () => ({ gemsAPI: gems }))
vi.mock("@/state/gems/book", () => ({ bookAPI: book }))
vi.mock("@/platform/api/api", async (original) => {
  const real = await original()
  return { ...real, filesAPI: { ...real.filesAPI, ...files } }
})

import GemTab from "@/features/gems/page/GemTab.vue"
import { backToAsker, connecting } from "@/state/setup/state"
import { useNodeProcessStore } from "@/state/machines/nodeProcess"
import { useGemsStore } from "@/state/gems/gems"
import { fakeGemsAPI, gemRow } from "@/features/gems/testing"
import { useConversationsStore } from "@/state/sessions/conversations"
import { _resetWaitingForTests } from "@/features/waiting/useWaiting"
import { useTabsStore } from "@/state/tabs/tabs"
import { useLocaleStore } from "@/platform/i18n/locale"
import api, { settingsAPI } from "@/platform/api/api"
import { loadLocale } from "@/platform/i18n/locales"

beforeAll(() => loadLocale("zh-TW"))

const HOUR = 3600
const wake = (seq, ago, more = {}) => ({
  seq,
  started: Date.now() / 1000 - ago,
  ended: Date.now() / 1000 - ago + 60,
  why: [{ kind: "look", text: "" }],
  outcome: "done",
  nothing: true,
  error: "",
  said: "",
  did: [],
  ...more,
})

let wrapper
async function open() {
  wrapper = mount(GemTab, {
    props: { tab: { kind: "gem", id: "gem:ruby" } },
    // The conversation itself is told by the journeys.
    global: { plugins: [ElementPlus], stubs: { AttachTab: true } },
  })
  await flushPromises()
}
const part = (name) => wrapper.find(`[data-test="${name}"]`)
const inMenu = (name) => document.querySelector(`.el-dropdown-menu [data-test=${name}]`)
/** Open the menu of its picture; the row `name` of it. */
async function menu(name) {
  if (!inMenu(name)) await part("gem-menu").trigger("click")
  await vi.waitFor(() => expect(inMenu(name)).toBeTruthy())
  return inMenu(name)
}
async function choose(name) {
  ;(await menu(name)).click()
  await flushPromises()
}

beforeEach(() => {
  localStorage.clear()
  setActivePinia(createPinia())
  Object.assign(gems, fakeGemsAPI())
  book.read = vi.fn(async () => Promise.reject({ response: { status: 404 } }))
})
afterEach(() => {
  wrapper.unmount()
  _resetWaitingForTests()
})
// A part that the last test asked for is still on its way.
afterAll(() => vi.dynamicImportSettled())

it("says that it lives in another KT, and shows it once it came here", async () => {
  const here = gems.get
  gems.list = vi.fn(async () => [gemRow({ id: "ruby", state: "elsewhere", next_wake: null })])
  gems.get = vi.fn(async () => {
    throw Object.assign(new Error("409"), { response: { status: 409, data: { detail: "No." } } })
  })
  await open()
  expect(part("gem-notes").text()).toBe(
    "This Gems lives in another KT that runs on this computer. Look there.",
  )
  expect(part("gem-menu").attributes("disabled")).toBeDefined()
  gems.list = vi.fn(async () => [gemRow({ id: "ruby" })])
  gems.get = here
  await useGemsStore().load()
  await flushPromises()
  await flushPromises()
  expect(part("gem-menu").attributes("disabled")).toBeUndefined()
})

it("says what it used in the last days", async () => {
  gems.used = vi.fn(async () => ({
    days: 7,
    tokens: 1_240_000,
    cost_usd: 1.5,
    covered_usd: 0,
    covered_tokens: 0,
    unpriced_tokens: 0,
  }))
  await open()
  expect((await menu("gem-used")).textContent).toMatch(/7.*1\.2M.*\$1\.50/)
})

it("shows the diary: results first seen now, quiet wakes as one line, sessions to open", async () => {
  const told = [
    { do: "started", session: "s1", title: "Fix the tests" },
    {
      do: "told",
      text: "The tests pass again:\nrun `git merge gem/ruby`.",
      result: "r1",
      files: ["D:\\code\\out\\report.pdf"],
    },
    { do: "stop", session: "s1", place: "s1/helper", at: 5 },
    { do: "wrote", session: "helper_e66", title: "Notes", text: "Go on." },
  ]
  gems.diary.mockResolvedValue({
    entries: [
      wake(9, 1 * HOUR, { nothing: false, did: told }),
      wake(8, 40 * 24 * HOUR, { said: "All tests are green." }),
      wake(7, 40 * 24 * HOUR + 60),
    ],
    more: false,
  })
  gems.results.mockResolvedValue([
    { id: "r1", at: 60, text: "The tests pass again.", opened: null },
  ])
  await open()
  expect(part("diary-wake").text()).toContain("New")
  expect(part("diary-told").text()).toContain("run git merge gem/ruby.")
  expect(gems.opened).toHaveBeenCalledWith("ruby", "r1")
  expect(wrapper.findAll('[data-test="diary-quiet"]')).toHaveLength(1)
  expect(part("diary-quiet").text()).toContain("Woke 2 times")
  await part("diary-quiet-more").trigger("click")
  expect(part("diary-quiet").text()).toContain("All tests are green.")
  await part("diary-more").trigger("click")
  expect(part("diary-wake").text()).toContain("s1 · stopped this session")
  expect(part("diary-wake").text()).toContain("Wrote to Notes: Go on.")
  const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {})
  URL.createObjectURL = () => "blob:x"
  URL.revokeObjectURL = () => {}
  expect(part("diary-file").text()).toBe("report.pdf")
  await part("diary-file").trigger("click")
  await flushPromises()
  expect(files.readBlob).toHaveBeenCalledWith("D:\\code\\out\\report.pdf")
  expect(click).toHaveBeenCalled()
  const openTab = vi.spyOn(useTabsStore(), "openTab")
  await part("diary-session-s1").trigger("click")
  expect(openTab).toHaveBeenCalledWith(expect.objectContaining({ id: "session:s1" }))
})

it("leads from what waits for the user, below the diary, to its card", async () => {
  const row = { ...gemRow(), session_id: "graph_1", creature_id: "c1" }
  gems.get.mockResolvedValue(row)
  const asked = { creature: "Ruby", id: "q_aaaaaa-1", text: "Merge it?", asked_at: 5, wait: false }
  const session = {
    runtime_id: "graph_1",
    is_live: true,
    title: "Ruby",
    creatures: [],
    questions: [asked],
  }
  useConversationsStore().rows = [
    session,
    {
      ...session,
      runtime_id: "graph_2",
      questions: [{ ...asked, id: "q_bbbbbb-1", text: "Not hers" }],
    },
  ]
  await open()
  await choose("gem-diary-only")
  // Beside the diary the panel has it.
  expect(part("gem-panel-asks").text()).toContain("Merge it?")
  expect(part("gem-asks").exists()).toBe(false)
  await part("gem-view-list").trigger("click")
  expect(part("gem-asks").text()).toContain("Merge it?")
  expect(part("gem-asks").text()).not.toContain("Not hers")
  await part("gem-ask-q_aaaaaa-1").trigger("click")
  expect(part("gem-diary").exists()).toBe(false)
  await part("gem-view-list").trigger("click")
  await choose("gem-diary-only")
  expect(part("gem-diary").exists()).toBe(true)
  await part("waiting-row-q_aaaaaa-1").trigger("click")
  await flushPromises()
  expect(part("gem-diary").exists()).toBe(false)
})

it("keeps what the user changes in the book, and overwrites nobody unseen", async () => {
  const line = {
    id: "l1",
    text: "Likes tea.",
    at: Date.now() / 1000,
    by: { name: "Ruby" },
    from: null,
  }
  let lines = [line]
  book.read = vi.fn(async () => ({ pages: [{ id: "portrait", title: "About you", lines }] }))
  book.change = vi.fn(async (id, { text, was, due = lines[0].due }) => {
    if (was !== lines[0].text) throw { response: { status: 409, data: { detail: lines[0] } } }
    return (lines = [{ ...lines[0], text, due, by: null }])[0]
  })
  book.add = vi.fn(async ({ text, due }) => (lines = [{ ...line, id: "l3", text, due }])[0])
  book.remove = vi.fn(async (id) => void (lines = lines.filter((one) => one.id !== id)))
  book.restore = vi.fn(async () => void (lines = [line, second]))
  gems.get.mockResolvedValue({ ...gemRow(), session_id: "graph_1", creature_id: "c1" })
  const session = { runtime_id: "graph_1", saved_name: "gem_1", is_live: true, creatures: [] }
  useConversationsStore().rows = [session]
  const own = { session: "gem_1", title: "Ruby" }
  line.from = own
  await open()
  const shown = () => part("gem-book").text()
  expect(shown()).toContain("Likes tea.")
  // The talk of today is the one that stands here.
  expect(part("book-from").exists()).toBe(false)
  for (const [more, says] of [
    [{ at: line.at - 48 * HOUR, from: own }, "from your talk"],
    [
      { by: { name: "Lapis" }, from: { session: "gem_2", title: "Lapis" } },
      "from your talk with Lapis",
    ],
    [{ from: { session: "s1", title: "Order page" } }, "from “Order page”"],
  ]) {
    lines = [{ ...line, ...more }]
    wrapper.unmount()
    await open()
    expect(part("book-from").text()).toBe(says)
  }
  const second = { ...line, id: "l2", text: "Reads the news." }
  lines = [line, second]
  wrapper.unmount()
  await open()

  await part("book-edit").trigger("click")
  expect(part("book-gone").exists()).toBe(false)
  await wrapper.find("[data-test=gem-book] textarea").setValue("Likes coffee.")
  // Another writes meanwhile, and the page reads it before the user saves.
  lines = [{ ...line, text: "Likes green tea." }, second]
  await part("book-remove").trigger("click")
  await flushPromises()
  await part("book-save").trigger("click")
  await flushPromises()
  expect(part("book-newer").text()).toContain("Likes green tea.")
  expect(lines[0].text).toBe("Likes green tea.")
  await part("book-save").trigger("click")
  await flushPromises()
  expect(lines[0].text).toBe("Likes coffee.")
  expect(shown()).toContain("Likes coffee.")

  await part("book-remove").trigger("click")
  await flushPromises()
  expect(shown()).not.toContain("coffee")
  await part("book-undo").trigger("click")
  await flushPromises()
  expect(shown()).toContain("Likes tea.")

  // What the user writes stays when somebody takes the line out, and so does its day.
  lines = [{ ...line, due: "01-03" }, second]
  wrapper.unmount()
  await open()
  await part("book-edit").trigger("click")
  expect(part("book-day").element.value).toMatch(/^20\d\d-01-03$/)
  await wrapper.find("[data-test=gem-book] textarea").setValue("Likes cocoa.")
  lines = [second]
  await part("book-remove").trigger("click")
  await flushPromises()
  expect(part("book-gone").exists()).toBe(true)
  await part("book-save").trigger("click")
  await flushPromises()
  expect(lines.map((one) => [one.text, one.due])).toEqual([["Likes cocoa.", "01-03"]])
  expect(shown()).toContain("Likes cocoa.")
})

it("shows no book where the server has none", async () => {
  await open()
  expect(part("gem-work").exists()).toBe(true)
  expect(part("gem-book").exists()).toBe(false)
})

it.each([
  ["failed", "This wake did not finish."],
  ["interrupted", "You stopped it."],
])("shows what a wake that %s had sent, and then how it ended", async (outcome, ended) => {
  const did = [{ do: "told", text: "The dentist moved to 17:00.", result: "r1" }]
  gems.diary.mockResolvedValue({
    entries: [wake(1, HOUR, { nothing: false, outcome, did, trouble: null })],
    more: false,
  })
  await open()
  const said = part("diary-wake").text()
  expect(said.indexOf("The dentist moved to 17:00.")).toBeGreaterThan(0)
  expect(said.indexOf(ended)).toBeGreaterThan(said.indexOf("17:00"))
})

it("says what a wake cost: money first, and what came from the cache apart", async () => {
  const tokens = { in: 287_687, cached: 256_201, out: 16_778 }
  const paid = { cost_usd: 0.254, covered_usd: 0, covered_tokens: 0, unpriced_tokens: 0 }
  const covered = { ...paid, covered_usd: 0.254, covered_tokens: 304_465 }
  const entry = (seq, more) =>
    wake(seq, seq * 60, { nothing: false, said: "Done.", tokens, ...more })
  gems.diary.mockResolvedValue({
    entries: [
      entry(1, { cost: paid }),
      entry(2, { cost: covered }),
      entry(3),
      // It only had pictures made, which cost money and no tokens.
      entry(5, { tokens: { in: 0, cached: 0, out: 0 }, cost: paid }),
      wake(4, 300, { tokens, cost: paid }),
    ],
    more: false,
  })
  await open()
  for (const more of wrapper.findAll('[data-test="diary-more"], [data-test="diary-quiet-more"]'))
    await more.trigger("click")
  const [quiet, pictures, unknown, subscription, api] = wrapper
    .findAll('[data-test="diary-cost"]')
    .map((one) => one.text())
  const read = "287.7K in (256.2K of it cached), 16.8K out"
  expect(api).toBe(`1 min · $0.25 · ${read}`)
  expect(subscription).toBe(`1 min · Part of your subscription · $0.25 if paid by API · ${read}`)
  expect(unknown).toBe(`1 min · ${read}`)
  expect(pictures).toBe("1 min · $0.25")
  expect(quiet).toBe(api)
})

it("has a session loaded that is not, and shows the diary until then", async () => {
  let loaded
  gems.open.mockReturnValue(new Promise((resolve) => (loaded = resolve)))
  await open()
  expect(gems.open).toHaveBeenCalledWith("ruby")
  expect(part("gem-diary").exists()).toBe(true)
  loaded({ session_id: "g1", creature_id: "c1" })
  await flushPromises()
  expect(gems.open).toHaveBeenCalledTimes(1)
})

it("wakes, rests and says so", async () => {
  await open()
  expect(part("gem-state").text()).toMatch(/^Wakes .* Time to look around$/)
  expect(part("gem-work").text()).toContain("within a minute")
  gems.get.mockResolvedValue(gemRow({ state: "working" }))
  await choose("gem-wake")
  expect(gems.wake).toHaveBeenCalledWith("ruby")
  expect(part("gem-state").text()).toBe("Working")
  gems.get.mockResolvedValue(gemRow({ state: "resting" }))
  await choose("gem-rest")
  expect(part("gem-state").text()).toMatch(/^Rests until/)
  expect(part("gem-work").text()).not.toContain("within a minute")
  await choose("gem-end-rest")
  expect(gems.rest).toHaveBeenLastCalledWith("ruby", { end: true })
})

it("shows at once what the list knows of it, and an empty diary only when it is one", async () => {
  useGemsStore().put(gemRow())
  let answer
  gems.diary.mockReturnValue(new Promise((resolve) => (answer = resolve)))
  await open()
  expect(part("gem-state").text()).toMatch(/^Wakes/)
  expect(part("gem-diary").text()).toBe("")
  answer({ entries: [], more: false })
  await flushPromises()
  expect(part("gem-diary").text()).toBe("Nothing yet.")
})

it("says in the words of the page what stopped a wake, and that KT does not answer", async () => {
  const cut = { error: "KT stopped in the middle of it", trouble: { kind: "cut", text: "" } }
  gems.get.mockResolvedValue(gemRow({ failures: 1, ...cut }))
  useLocaleStore().setLocale("zh-TW")
  await open()
  expect(part("gem-failed").text()).toContain("KT 在中途停止或重新啟動了")
  expect(part("gem-connect").exists()).toBe(false)
  gems.get.mockResolvedValue(gemRow({ failures: 1, trouble: { kind: "model", text: "" } }))
  wrapper.unmount()
  await open()
  expect(part("gem-failed").text()).toContain("KT 還沒有模型")
  await part("gem-connect").trigger("click")
  expect(connecting.value).toBe(true)
  // Once there is a model, it does not wait for its next time.
  expect(gems.wake).not.toHaveBeenCalled()
  backToAsker()
  expect(gems.wake).toHaveBeenCalledWith("ruby")
  const away = { kind: "away", text: "Connection refused" }
  gems.get.mockResolvedValue(gemRow({ failures: 1, trouble: away }))
  gems.diary.mockResolvedValue({
    entries: [wake(1, 60, { nothing: false, outcome: "failed", trouble: away })],
    more: false,
  })
  wrapper.unmount()
  await open()
  expect(part("gem-failed").text()).toContain("連不上它的模型")
  expect(part("gem-failed").text()).not.toContain("refused")
  await part("diary-more").trigger("click")
  expect(part("diary-wake").text()).toContain("連不上它的模型 · Connection refused")
  const silent = Object.assign(new Error("Network Error"), { code: "ERR_NETWORK" })
  gems.wake.mockRejectedValue(silent)
  await choose("gem-wake")
  expect(wrapper.find('[role="alert"]').text()).toContain("KT 沒有回應")
  useLocaleStore().setLocale("en")
})

it("says that it sleeps while the process of the creatures is stopped", async () => {
  await open()
  const why = { response: { status: 503, data: { detail: "The part of KohakuTerrarium" } } }
  for (const one of ["get", "diary", "work", "results"]) gems[one].mockRejectedValue(why)
  const at = new Date(2026, 0, 5, 14, 20).getTime() / 1000
  useNodeProcessStore().status = { separate: true, state: "stopped", next_try: at }
  await choose("gem-wake")
  expect(part("gem-state").text()).toContain("tries again at 14:20")
  expect(part("gem-state").text()).not.toContain("Next")
  expect(wrapper.find('[role="alert"]').exists()).toBe(false)
  for (const one of ["gem-wake", "gem-rest"])
    expect((await menu(one)).getAttribute("aria-disabled"), one).toBe("true")
})

it("tells of an entry that comes back only when, and of one for once that it waits", async () => {
  const item = { state: "open", source: "manager", note: "" }
  gems.work.mockResolvedValue([
    { ...item, id: "g1", what: "daily", wake: { kind: "daily", at: "15:00" } },
    { ...item, id: "g2", what: "plain", wake: null },
  ])
  await open()
  expect(part("gem-work-g1").text()).not.toContain("Not started")
  expect(part("gem-work-g1").text()).toContain("15:00")
  expect(part("gem-work-g2").text()).toContain("Not started")
})

it("closes when the Gem is removed, here or somewhere else, and asks no more", async () => {
  const closeTab = vi.spyOn(useTabsStore(), "closeTab")
  vi.spyOn(ElMessageBox, "confirm").mockResolvedValue()
  await open()
  let removed
  gems.remove.mockReturnValue(new Promise((resolve) => (removed = resolve)))
  await part("gem-view-settings").trigger("click")
  await flushPromises()
  await part("gem-remove").trigger("click")
  await flushPromises()
  const asked = gems.get.mock.calls.length
  useGemsStore().put({ id: "ruby", state: "working" })
  await flushPromises()
  removed()
  await flushPromises()
  expect(closeTab).toHaveBeenCalledWith("gem:ruby")
  expect(gems.get).toHaveBeenCalledTimes(asked)
  wrapper.unmount()

  closeTab.mockClear()
  await open()
  const missing = Object.assign(new Error("404"), { response: { status: 404, data: {} } })
  gems.get.mockRejectedValue(missing)
  gems.list.mockResolvedValue([])
  await useGemsStore().load()
  await flushPromises()
  expect(closeTab).toHaveBeenCalledWith("gem:ruby")
})

it("shows the length its conversation is kept at, also one that was set elsewhere", async () => {
  vi.spyOn(settingsAPI, "getDefaultModel").mockResolvedValue({ default_model: "gemini/neon" })
  gems.get.mockResolvedValue(gemRow({ settings: { ...gemRow().settings, compact_at: 60_000 } }))
  await open()
  await part("gem-view-settings").trigger("click")
  await flushPromises()
  const sizes = wrapper
    .findAllComponents({ name: "ElSelect" })
    .find((one) => one.attributes("data-test") === "gem-length")
  expect(sizes.text()).toContain("60K")
  const saved = async () => {
    await part("gem-save").trigger("click")
    await flushPromises()
    const { model, settings } = gems.change.mock.calls.at(-1)[1]
    return [model, settings?.compact_at]
  }
  // A context chosen with the model is this length; one chosen here afterwards takes its place.
  const model = wrapper.findComponent({ name: "ModelChoice" })
  const choose = () => model.props("save")("gemini/neon@context=600k,reasoning=high")
  choose()
  await flushPromises()
  expect(sizes.text()).toContain("600K")
  expect(model.props("length")).toBe(600_000)
  sizes.vm.$emit("update:modelValue", 0)
  await flushPromises()
  expect(await saved()).toEqual(["gemini/neon@reasoning=high", 0])
  choose()
  await flushPromises()
  expect(await saved()).toEqual(["gemini/neon@context=600k,reasoning=high", 600_000])
})

it("names the branch for its own ideas after the Gem, where a project is in git", async () => {
  const settings = async () => {
    await open()
    await part("gem-view-settings").trigger("click")
    await flushPromises()
  }
  await settings()
  await part("gem-name").setValue("Red Ruby")
  expect(part("gem-ideas-branch").text()).toContain("gem/red-ruby")
  await part("gem-name").setValue("")
  expect(part("gem-ideas-branch").text()).not.toContain("gem/")
  wrapper.unmount()
  gems.options.mockResolvedValue({ ...(await gems.options()), git: false })
  await settings()
  expect(part("gem-ideas-branch").text()).toBe("Beside the project; your files stay as they are")
})

it("saves quiet hours and notices with the settings", async () => {
  await open()
  await part("gem-view-settings").trigger("click")
  await flushPromises()
  expect(part("gem-changed").exists()).toBe(false)
  await part("gem-quiet_from").setValue("22:30")
  await part("gem-discard").trigger("click")
  expect(part("gem-changed").exists()).toBe(false)
  expect(part("gem-quiet_from").element.value).toBe("22:00")
  await part("gem-quiet_from").setValue("23:30")
  await part("gem-app-notices").trigger("click")
  await part("gem-save").trigger("click")
  const [id, draft] = gems.change.mock.calls[0]
  expect(id).toBe("ruby")
  expect(draft.settings).toMatchObject({
    quiet_from: "23:30",
    quiet_to: "08:00",
    app_notices: false,
  })
})

it("keeps what is changed in the settings and not saved, also over a change from elsewhere", async () => {
  const settings = async () => {
    await part("gem-view-settings").trigger("click")
    await flushPromises()
  }
  await open()
  await settings()
  expect(part("gem-unsaved").exists()).toBe(false)
  await part("gem-quiet_from").setValue("23:30")
  await settings()
  expect(part("gem-unsaved").exists()).toBe(true)
  expect(part("gem-view-settings").attributes("title")).toBe("Settings · unsaved")
  // Its page is closed, and another device calls it Red and lets it be quiet for longer.
  wrapper.unmount()
  const row = gemRow({ name: "Red" })
  Object.assign(row.settings, { quiet_from: "21:00", quiet_to: "09:00" })
  gems.get.mockResolvedValue(row)
  await open()
  await settings()
  const shown = () =>
    ["gem-name", "gem-quiet_from", "gem-quiet_to"].map((one) => part(one).element.value)
  expect(shown()).toEqual(["Red", "23:30", "09:00"])
  gems.change = vi.fn(async (id, values) => {
    gems.get.mockResolvedValue({ ...row, ...values })
    return { ...row, ...values, id }
  })
  await part("gem-save").trigger("click")
  await flushPromises()
  expect(part("gem-changed").exists()).toBe(false)
  await part("gem-name").setValue("Blue")
  await part("gem-discard").trigger("click")
  expect(shown()).toEqual(["Red", "23:30", "09:00"])
  await settings()
  expect(part("gem-unsaved").exists()).toBe(false)
})

it("offers the time of this device to a Gems with another clock", async () => {
  const offset = -new Date().getTimezoneOffset()
  const here = Intl.DateTimeFormat().resolvedOptions().timeZone
  gems.get.mockResolvedValue({ ...gemRow(), utc_offset: offset })
  await open()
  await part("gem-view-settings").trigger("click")
  await flushPromises()
  expect(part("gem-other-clock").exists()).toBe(false)
  wrapper.unmount()

  gems.get.mockResolvedValue({ ...gemRow(), utc_offset: offset - 60 })
  await open()
  await part("gem-view-settings").trigger("click")
  await flushPromises()
  await part("gem-use-clock").trigger("click")
  await part("gem-save").trigger("click")
  expect(gems.change.mock.calls[0][1].settings.timezone).toBe(here)
})

it("keeps what on the phone wakes a Gems beside its times", async () => {
  const known = [
    { what: "tag", which: "door" },
    { what: "left", which: "home" },
    { what: "charging", which: "" },
  ]
  const asked = vi.spyOn(api, "get").mockImplementation(async (path) => ({
    data: path === "/happenings" ? { happenings: known } : [],
  }))
  const row = gemRow()
  gems.get.mockResolvedValue({
    ...row,
    settings: { ...row.settings, wakes_on: [{ what: "unplugged" }] },
  })
  await open()
  await part("gem-view-settings").trigger("click")
  await flushPromises()
  await part("gem-add-happening").trigger("click")
  await flushPromises()
  // The fields are in a layer over the page.
  const over = (name) => new DOMWrapper(document.querySelector(`[data-test=${name}]`))
  await over("raise-schedule-kind").find("select").setValue("tag")
  await flushPromises()
  const offered = [...document.querySelectorAll("datalist option")].map((one) => one.value)
  expect(offered).toEqual(["door"])
  await over("raise-tag").setValue("desk")
  await part("gem-happening-remove-0").trigger("click")
  await part("gem-save").trigger("click")
  expect(gems.change.mock.calls[0][1].settings.wakes_on).toEqual([{ what: "tag", which: "desk" }])
  asked.mockRestore()
})

it("begins at the chat apps once when the setup asked for one", async () => {
  gems.chat.mockResolvedValue({
    apps: [{ name: "discord", title: "Discord", steps: ["Open it."] }],
    links: [],
  })
  useGemsStore().beginChat = "ruby"
  await open()
  await flushPromises()
  expect(part("gem-chat-connect").exists()).toBe(true)
  wrapper.unmount()
  await open()
  expect(part("gem-diary").exists()).toBe(true)
})
