import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/features/canvas/store/pearlsApi", () => ({
  pearlsAPI: { everywhere: vi.fn(), removeSaved: vi.fn(), version: vi.fn(async () => ({})) },
  savedPicture: (pearl) => `file of ${pearl.artifact}`,
  smallPicture: (pearl) => `picture of ${pearl.artifact}`,
}))
vi.mock("element-plus", () => ({
  ElMessage: { error: vi.fn(), warning: vi.fn() },
}))
vi.mock(
  "@/platform/ws/serverChanges/feed",
  () => import("@/platform/ws/serverChanges/testing/news"),
)

import { ElMessage } from "element-plus"

import { UNDO_MS } from "@/features/attention/deleteWithUndo"
import ToastCenter from "@/features/attention/ToastCenter.vue"
import { pearlsAPI } from "@/features/canvas/store/pearlsApi"
import PearlLook from "@/features/canvas/look/PearlLook.vue"
import { useWantedPearl } from "@/features/canvas/store/wantedPearl"
import { useConversationsStore } from "@/features/shell/store/conversations"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { tellChanged } from "@/platform/ws/serverChanges/testing/news"
import { useAuthStore } from "@/platform/hosts/auth"
import PearlsPage from "./PearlsPage.vue"

const made = (id, session, extra = {}) => ({
  pearl_id: id,
  session,
  creature: "lead",
  kind: "doc",
  title: `Title ${id}`,
  latest: 2,
  made_at: Date.now() / 1000 - 7200,
  artifact: "pearls/docs/a b.md",
  excerpt: `Text of ${id}`,
  same_as: `${id} in ${session}`,
  in_sessions: [session],
  in_text: [],
  ...extra,
})
const answer = (pearls, unread = 0, total = pearls.length) => ({
  pearls,
  sessions: {
    s1: {
      name: "s1",
      title: "Reports",
      project: { id: "p", name: "limiter", above: "shop" },
      node_id: "",
    },
    "s 2": { name: "s 2", title: "", summary: "Pictures", project: null, node_id: "box" },
  },
  projects: [
    { id: "p", name: "limiter", above: "shop" },
    { id: "none", name: "" },
  ],
  total,
  unread,
})

let conversations, tabs
beforeEach(() => {
  setActivePinia(createPinia())
  vi.clearAllMocks()
  pearlsAPI.everywhere.mockReset()
  conversations = useConversationsStore()
  conversations.fetchAll = vi.fn(async () => {})
  conversations.openSurface = vi.fn(async (row) => row.runtime_id)
  tabs = useTabsStore()
  tabs.createSession = vi.fn(async () => "g9")
})
afterEach(() => vi.useRealTimers())

const count = (w) => w.find('[data-test="pearls-count"]').text()
const search = (w, words) => w.find('[data-test="pearls-search"]').setValue(words)
const openSession = (w, id) => w.find(`[data-test="pearl-session-${id}"]`).trigger("click")
const tile = (w, id) => w.find(`[data-test="pearl-tile-${id}"]`)

describe("PearlsPage", () => {
  it("shows what is made and deleted elsewhere, and keeps the search", async () => {
    pearlsAPI.everywhere.mockResolvedValue(answer([made("d1", "s1")]))
    const w = mount(PearlsPage)
    await flushPromises()
    vi.useFakeTimers()
    await search(w, "harbour")
    await vi.advanceTimersByTimeAsync(300)
    pearlsAPI.everywhere.mockResolvedValue(answer([made("d2", "s1")]))
    tellChanged("pearls")
    await flushPromises()
    expect(tile(w, "d1").exists()).toBe(false)
    expect(tile(w, "d2").exists()).toBe(true)
    expect(pearlsAPI.everywhere.mock.lastCall[0]).toMatchObject({ search: "harbour" })
    w.unmount()
  })

  it("shows what each pearl is and keeps asking while sessions are left to read", async () => {
    const image = made("i1", "s 2", { kind: "image", artifact: "generated/ü 1.png", excerpt: "" })
    let last
    pearlsAPI.everywhere
      .mockResolvedValueOnce(answer([made("d1", "s1")], 3))
      .mockReturnValueOnce(new Promise((resolve) => (last = resolve)))
    const w = mount(PearlsPage)
    await flushPromises()
    expect(w.find('[data-test="pearls-unread"]').text()).toContain("3")
    for (const word of ["Title d1", "limiter (shop)", "Version 2", "lead", "Reports", "2 hr"])
      expect(tile(w, "d1").text()).toContain(word)

    last(answer([made("d1", "s1"), image]))
    await flushPromises()
    expect(w.find('[data-test="pearls-unread"]').exists()).toBe(false)
    expect(tile(w, "i1").text()).toContain("Pictures")
    const picture = tile(w, "i1").find("img")
    expect(picture.attributes("src")).toBe("picture of generated/ü 1.png")
    await picture.trigger("error")
    expect(tile(w, "i1").find("img").exists()).toBe(false)
    expect(count(w)).toBe("2")
    expect(pearlsAPI.everywhere).toHaveBeenCalledTimes(2)
  })

  it("says who gave a pearl, which has no conversation to go to", async () => {
    const found = answer([made("d1", "s1"), made("g1", "pearl_1", { made_by: "user" })])
    found.sessions.pearl_1 = { name: "pearl_1", given: { kind: "pearl", by: "mira" } }
    pearlsAPI.everywhere.mockResolvedValue(found)
    const auth = useAuthStore()
    auth.capabilitiesByHost = { _same_origin: { multi_user: { enabled: true } } }
    auth.sameOriginUser = { id: 2, username: "jo" }
    const w = mount(PearlsPage)
    await flushPromises()
    expect(tile(w, "g1").text()).toContain("From mira")
    const offered = (id) =>
      ["session", "give", "delete"].filter((act) =>
        w.find(`[data-test=pearl-${act}-${id}]`).exists(),
      )
    expect(offered("g1")).toEqual(["give", "delete"])
    expect(offered("d1")).toEqual(["session", "give", "delete"])
    const files = (id) => tile(w, id).findComponent(PearlLook).props("files")
    expect(files("g1")).toEqual({ session: "pearl_1", creature: "lead" })
    expect(files("d1")).toBe(null)
    auth.sameOriginUser = null
    await flushPromises()
    expect(offered("d1")).toEqual(["session", "delete"])
  })

  it("does not ask for ever when running sessions keep changing", async () => {
    pearlsAPI.everywhere.mockResolvedValue(answer([made("d1", "s1")], 2))
    const w = mount(PearlsPage)
    await flushPromises()
    expect(pearlsAPI.everywhere).toHaveBeenCalledTimes(2)
    expect(w.find('[data-test="pearls-unread"]').exists()).toBe(false)
  })

  it("filters by kind and words, drops an older answer, and pages", async () => {
    vi.useFakeTimers()
    const all = Array.from({ length: 90 }, (_, i) => made(`d${i}`, "s1"))
    // One answer holds at most 50 here.
    pearlsAPI.everywhere.mockImplementation(async ({ limit, offset }) =>
      answer(all.slice(offset, offset + Math.min(limit, 50)), 0, all.length),
    )
    const w = mount(PearlsPage)
    await flushPromises()
    const shown = () => w.findAll(".pearl-tile-open").map((title) => title.text())
    expect(shown()).toEqual(all.slice(0, 60).map((p) => p.title))
    all.unshift(made("new", "s1"))
    await w.find('[data-test="pearls-more"]').trigger("click")
    await flushPromises()
    expect(shown()).toEqual(all.map((p) => p.title))
    expect(w.find('[data-test="pearls-more"]').exists()).toBe(false)

    let old
    pearlsAPI.everywhere.mockReturnValueOnce(new Promise((resolve) => (old = resolve)))
    await w.find('[data-test="pearl-kind-code"]').trigger("click")
    pearlsAPI.everywhere.mockResolvedValueOnce(answer([]))
    await search(w, "late ")
    await vi.advanceTimersByTimeAsync(300)
    expect(pearlsAPI.everywhere.mock.lastCall[0]).toMatchObject({
      search: "late",
      kind: "code",
      limit: 60,
    })
    old(answer([made("old", "s1")]))
    await flushPromises()
    expect(w.find('[data-test="pearls-empty"]').text()).toBe("No pearls match.")
    expect(count(w)).toBe("0 / 91")
  })

  it("goes on where the user left, and says when a session is gone", async () => {
    const of = { s1: "Reports", s2: "make me a map" }
    const sessions = {
      s1: { name: "s1", title: of.s1 },
      s2: { name: "s2", agents: ["lead"], preview: of.s2 },
    }
    let there = [made("d1", "s1"), made("d2", "s2")]
    pearlsAPI.everywhere.mockImplementation(async ({ kind }) => {
      const pearls = there.filter((p) => !kind || p.kind === kind)
      const names = pearls.map((p) => [p.session, sessions[p.session]])
      const found = { pearls, sessions: Object.fromEntries(names), projects: [] }
      return { ...found, total: pearls.length, unread: 0 }
    })
    vi.useFakeTimers()
    const open = () => mount(PearlsPage, { attachTo: document.body })
    let w = open()
    await flushPromises()
    await search(w, "map")
    await vi.advanceTimersByTimeAsync(300)
    await w.find('[data-test="pearl-kind-doc"]').trigger("click")
    await flushPromises()
    expect(tile(w, "d2").text()).toContain(of.s2)
    w.element.scrollTop = 70
    w.unmount()

    w = open()
    expect(tile(w, "d2").exists()).toBe(true)
    expect(count(w)).toBe("2 / 2")
    expect(w.find('[data-test="pearls-search"]').element.value).toBe("map")
    expect(w.find('[data-test="pearl-kind-doc"]').attributes("aria-pressed")).toBe("true")
    await flushPromises()
    expect(w.element.scrollTop).toBe(70)

    there = there.slice(0, 1)
    const gone = Object.assign(new Error("404"), { response: { status: 404 } })
    tabs.createSession.mockRejectedValue(gone)
    await openSession(w, "d2")
    await flushPromises()
    expect(tile(w, "d2").exists()).toBe(false)
    expect(ElMessage.warning).toHaveBeenCalledOnce()
    // One that is still listed failed for another reason.
    await openSession(w, "d1")
    await flushPromises()
    expect(ElMessage.error).toHaveBeenCalledOnce()
    w.unmount()
  })

  it("marks the words that only the text has", async () => {
    const excerpt = "…leaves are out, *trim* the hedge."
    const link = "See [the plan](https://a.example/hedge)"
    const code = "def prune(hedge):\n    return hedge"
    const pearls = [
      made("d1", "s1", { excerpt, in_text: ["hedge", "trim"] }),
      made("c1", "s1", { kind: "code", excerpt: code, in_text: ["hedge"] }),
      made("d3", "s1", { excerpt: link, in_text: ["hedge"] }),
    ]
    pearlsAPI.everywhere.mockResolvedValue(answer(pearls))
    const w = mount(PearlsPage)
    await flushPromises()
    const text = (id) => tile(w, id).find(".pearl-tile-text").text()
    const marked = (id) =>
      tile(w, id)
        .findAll("mark")
        .map((one) => one.text())
    expect(text("d1")).toBe("…leaves are out, trim the hedge.")
    expect(marked("d1")).toEqual(["trim", "hedge"])
    expect(text("c1")).toBe("def prune(hedge):\n    return hedge")
    expect(marked("c1")).toEqual(["hedge", "hedge"])
    expect(marked("d3")).toEqual(["hedge"])
  })

  it("says who made it only where the session is not called so already", async () => {
    pearlsAPI.everywhere.mockResolvedValue(
      answer([made("d1", "s1"), made("d2", "s1", { creature: "Reports" })]),
    )
    const w = mount(PearlsPage)
    await flushPromises()
    expect(tile(w, "d1").text()).toContain("lead")
    expect(tile(w, "d2").text().split("Reports")).toHaveLength(2)
  })

  it("keeps to the project whose name on a card was clicked", async () => {
    pearlsAPI.everywhere.mockResolvedValue(answer([made("d1", "s1"), made("d2", "s 2")]))
    let w = mount(PearlsPage)
    await flushPromises()
    await w.find('[data-test="pearl-project-d1"]').trigger("click")
    await flushPromises()
    expect(pearlsAPI.everywhere.mock.lastCall[0]).toMatchObject({ project: "p" })
    expect(tabs.createSession).not.toHaveBeenCalled()
    w.unmount()
    w = mount(PearlsPage)
    await flushPromises()
    expect(pearlsAPI.everywhere.mock.lastCall[0]).toMatchObject({ project: "p" })
  })

  it("deletes all copies a card stands for once the notice is over, and none on undo", async () => {
    vi.useFakeTimers()
    const twice = made("d1", "s1", { in_sessions: ["s1", "s 2"] })
    const picture = made("i1", "s 2", { kind: "image", in_chat: true })
    let there = [twice, picture]
    pearlsAPI.everywhere.mockImplementation(async () => answer(there))
    const notices = mount(ToastCenter)
    let w = mount(PearlsPage)
    await flushPromises()
    const remove = (id) => w.find(`[data-test="pearl-delete-${id}"]`).trigger("click")

    await remove("d1")
    expect(tile(w, "d1").exists()).toBe(false)
    expect(count(w)).toBe("1")
    expect(notices.text()).toContain("Title d1")
    expect(notices.text()).toContain("2 sessions")
    await notices.find('[data-test="toast-action"]').trigger("click")
    expect(tile(w, "d1").exists()).toBe(true)
    await vi.advanceTimersByTimeAsync(UNDO_MS)
    expect(pearlsAPI.removeSaved).not.toHaveBeenCalled()

    pearlsAPI.removeSaved.mockRejectedValueOnce(new Error("disk full"))
    await remove("d1")
    await vi.advanceTimersByTimeAsync(UNDO_MS)
    expect(notices.text()).toContain("disk full")
    expect(tile(w, "d1").exists()).toBe(true)

    pearlsAPI.removeSaved.mockImplementationOnce(async ({ in_sessions: from }) => {
      expect(from).toEqual(["s1", "s 2"])
      there = [picture]
      return { node: "box", node_waits: true }
    })
    await remove("d1")
    await vi.advanceTimersByTimeAsync(UNDO_MS)
    expect(notices.text()).toContain("The copy on box")
    expect([tile(w, "d1").exists(), count(w)]).toEqual([false, "1"])

    // Who comes back before the time is over does not see it either.
    await remove("i1")
    expect(notices.text()).toContain("stays in the message")
    w.unmount()
    let deleted
    pearlsAPI.removeSaved.mockReturnValueOnce(
      new Promise((resolve) => (deleted = () => resolve((there = [])))),
    )
    w = mount(PearlsPage)
    await flushPromises()
    expect(tile(w, "i1").exists()).toBe(false)
    deleted()
    await flushPromises()
    expect(tile(w, "i1").exists()).toBe(false)
    notices.unmount()
  })

  it("opens a pearl by itself, and in its running session or one resumed first", async () => {
    pearlsAPI.everywhere.mockResolvedValue(answer([made("d1", "s1"), made("d2", "s 2")]))
    conversations.rows = [{ saved_name: "s1", runtime_id: "g1", is_live: true }]
    const w = mount(PearlsPage)
    await flushPromises()
    await tile(w, "d2").trigger("click")
    expect(tabs.activeTab).toMatchObject({ id: "pearl:s%202/lead/d2", name: "Title d2" })
    expect(tabs.createSession).not.toHaveBeenCalled()

    await openSession(w, "d1")
    await flushPromises()
    expect(conversations.openSurface).toHaveBeenCalledWith(conversations.rows[0], "chat")
    expect(tabs.createSession).not.toHaveBeenCalled()

    await openSession(w, "d2")
    await flushPromises()
    expect(tabs.createSession).toHaveBeenCalledWith(
      expect.objectContaining({ kind: "resume", sessionName: "s 2", onNode: "box" }),
    )
    const wanted = useWantedPearl()
    expect(wanted.bySession).toEqual({
      g1: { pearlId: "d1", creature: "lead" },
      g9: { pearlId: "d2", creature: "lead" },
    })

    // The tab that waits for a machine shows this pearl once that is back.
    vi.spyOn(tabs, "openWaiting").mockResolvedValueOnce(true)
    await openSession(w, "d2")
    await flushPromises()
    expect(wanted.bySession["s 2"]).toEqual({ pearlId: "d2", creature: "lead" })

    tabs.createSession.mockRejectedValueOnce(new Error("machine away"))
    await openSession(w, "d2")
    await flushPromises()
    expect(ElMessage.error.mock.lastCall[0].message).toContain("machine away")
    expect(tile(w, "d2").attributes("aria-busy")).toBe("false")
    expect(w.find('[data-test="pearl-session-d2"]').attributes("disabled")).toBeUndefined()
  })
})
