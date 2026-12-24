import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/features/canvas/store/pearlsApi", () => ({
  pearlsAPI: { everywhere: vi.fn(), removeSaved: vi.fn() },
  savedPicture: (pearl) => `picture of ${pearl.artifact}`,
}))
vi.mock("element-plus", () => ({
  ElMessage: { error: vi.fn(), warning: vi.fn(), success: vi.fn() },
  ElMessageBox: { confirm: vi.fn() },
}))

import { ElMessage, ElMessageBox } from "element-plus"

import { pearlsAPI } from "@/features/canvas/store/pearlsApi"
import { useWantedPearl } from "@/features/canvas/store/wantedPearl"
import { useConversationsStore } from "@/features/shell/store/conversations"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import PearlLibrary from "./PearlLibrary.vue"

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
  ...extra,
})
const answer = (pearls, unread = 0, total = pearls.length) => ({
  pearls,
  sessions: {
    s1: { name: "s1", title: "Reports", project: { id: "p", name: "limiter" }, node_id: "" },
    "s 2": { name: "s 2", title: "", summary: "Pictures", project: null, node_id: "box" },
  },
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

const tile = (w, id) => w.find(`[data-test="pearl-tile-${id}"]`)

describe("PearlLibrary", () => {
  it("shows what each pearl is and keeps asking while sessions are left to read", async () => {
    const image = made("i1", "s 2", { kind: "image", artifact: "generated/ü 1.png", excerpt: "" })
    let last
    pearlsAPI.everywhere
      .mockResolvedValueOnce(answer([made("d1", "s1")], 3))
      .mockReturnValueOnce(new Promise((resolve) => (last = resolve)))
    const w = mount(PearlLibrary)
    await flushPromises()
    expect(w.find('[data-test="pearl-library-unread"]').text()).toContain("3")
    expect(tile(w, "d1").text()).toContain("Text of d1")
    for (const word of ["Title d1", "limiter", "Version 2", "lead", "Reports", "2 hr"])
      expect(tile(w, "d1").text()).toContain(word)

    last(answer([made("d1", "s1"), image]))
    await flushPromises()
    expect(w.find('[data-test="pearl-library-unread"]').exists()).toBe(false)
    expect(tile(w, "i1").text()).toContain("Pictures")
    const picture = tile(w, "i1").find("img")
    expect(picture.attributes("src")).toBe("picture of generated/ü 1.png")
    await picture.trigger("error")
    expect(tile(w, "i1").find("img").exists()).toBe(false)
    expect(w.emitted("count").at(-1)).toEqual([2])
    expect(pearlsAPI.everywhere).toHaveBeenCalledTimes(2)
  })

  it("does not ask for ever when running sessions keep changing", async () => {
    pearlsAPI.everywhere.mockResolvedValue(answer([made("d1", "s1")], 2))
    const w = mount(PearlLibrary)
    await flushPromises()
    expect(pearlsAPI.everywhere).toHaveBeenCalledTimes(2)
    expect(w.find('[data-test="pearl-library-unread"]').exists()).toBe(false)
  })

  it("filters by kind and words, drops an older answer, and pages", async () => {
    vi.useFakeTimers()
    const all = Array.from({ length: 90 }, (_, i) => made(`d${i}`, "s1"))
    // One answer holds at most 50 here.
    pearlsAPI.everywhere.mockImplementation(async ({ limit, offset }) =>
      answer(all.slice(offset, offset + Math.min(limit, 50)), 0, all.length),
    )
    const w = mount(PearlLibrary, { props: { query: "" } })
    await flushPromises()
    const shown = () => w.findAll(".pearl-tile b").map((b) => b.text())
    expect(shown()).toEqual(all.slice(0, 60).map((p) => p.title))
    all.unshift(made("new", "s1"))
    await w.find('[data-test="pearl-library-more"]').trigger("click")
    await flushPromises()
    expect(shown()).toEqual(all.map((p) => p.title))
    expect(w.find('[data-test="pearl-library-more"]').exists()).toBe(false)

    let old
    pearlsAPI.everywhere.mockReturnValueOnce(new Promise((resolve) => (old = resolve)))
    await w.find('[data-test="pearl-kind-code"]').trigger("click")
    pearlsAPI.everywhere.mockResolvedValueOnce(answer([]))
    await w.setProps({ query: "late " })
    await vi.advanceTimersByTimeAsync(300)
    expect(pearlsAPI.everywhere.mock.lastCall[0]).toMatchObject({
      search: "late",
      kind: "code",
      limit: 60,
    })
    old(answer([made("old", "s1")]))
    await flushPromises()
    expect(w.find('[data-test="pearl-library-empty"]').text()).toBe("No pearls match.")
    expect(w.emitted("count").at(-1)).toEqual([91])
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
      return { pearls, sessions: Object.fromEntries(names), total: pearls.length, unread: 0 }
    })
    const frame = document.createElement("div")
    document.body.append(frame)
    const open = (query) => mount(PearlLibrary, { attachTo: frame, props: { query } })
    let w = open("")
    await flushPromises()
    w.unmount()
    w = open("map")
    await w.find('[data-test="pearl-kind-doc"]').trigger("click")
    await flushPromises()
    expect(tile(w, "d2").text()).toContain(of.s2)
    w.element.parentElement.scrollTop = 70
    w.unmount()

    w = open("map")
    expect(tile(w, "d2").exists()).toBe(true)
    expect(w.find('[data-test="pearl-kind-doc"]').attributes("aria-pressed")).toBe("true")
    await flushPromises()
    expect(w.element.parentElement.scrollTop).toBe(70)

    there = there.slice(0, 1)
    const gone = Object.assign(new Error("404"), { response: { status: 404 } })
    tabs.createSession.mockRejectedValue(gone)
    await tile(w, "d2").trigger("click")
    await flushPromises()
    expect(tile(w, "d2").exists()).toBe(false)
    expect(ElMessage.warning).toHaveBeenCalledOnce()
    // One that is still listed failed for another reason.
    await tile(w, "d1").trigger("click")
    await flushPromises()
    expect(ElMessage.error).toHaveBeenCalledOnce()
    w.unmount()

    w = open("other words")
    expect(w.emitted("count")).toEqual([[2]])
    expect(w.findAll(".pearl-tile")).toEqual([])
    w.unmount()
    frame.remove()
  })

  it("deletes one after asking, also while its machine is away", async () => {
    const picture = made("d2", "s 2", { kind: "image", in_chat: true })
    let there = [made("d1", "s1"), picture]
    pearlsAPI.everywhere.mockImplementation(async () => answer(there))
    const questions = []
    ElMessageBox.confirm.mockImplementation(async (question) => {
      questions.push(mount({ render: () => question }).text())
    })
    const w = mount(PearlLibrary)
    await flushPromises()
    const remove = async (id) => {
      await w.find(`[data-test="pearl-delete-${id}"]`).trigger("click")
      await vi.dynamicImportSettled()
      await flushPromises()
    }
    there = [picture]
    pearlsAPI.removeSaved.mockResolvedValueOnce({ node: "box", node_waits: true })
    await remove("d1")
    expect(ElMessage.success.mock.lastCall[0]).toContain("The copy on box")
    expect(pearlsAPI.removeSaved.mock.lastCall[0]).toMatchObject({
      session: "s1",
      creature: "lead",
      pearl_id: "d1",
    })
    expect(tile(w, "d1").exists()).toBe(false)
    expect(w.emitted("count").at(-1)).toEqual([1])
    there = []
    pearlsAPI.removeSaved.mockResolvedValueOnce({ node: "", node_waits: false })
    await remove("d2")
    expect(ElMessage.success.mock.lastCall[0]).not.toContain("box")
    // Only a picture that a message shows stays there.
    expect(questions.map((text) => text.includes("stays in the message"))).toEqual([false, true])
    expect(questions[0]).toContain("Reports")
  })

  it("opens a pearl in its running session, or resumes the session first", async () => {
    pearlsAPI.everywhere.mockResolvedValue(answer([made("d1", "s1"), made("d2", "s 2")]))
    conversations.rows = [{ saved_name: "s1", runtime_id: "g1", is_live: true }]
    const w = mount(PearlLibrary)
    await flushPromises()
    await tile(w, "d1").trigger("click")
    await flushPromises()
    expect(conversations.openSurface).toHaveBeenCalledWith(conversations.rows[0], "chat")
    expect(tabs.createSession).not.toHaveBeenCalled()

    await tile(w, "d2").trigger("click")
    await flushPromises()
    expect(tabs.createSession).toHaveBeenCalledWith(
      expect.objectContaining({ kind: "resume", sessionName: "s 2", onNode: "box" }),
    )
    const wanted = useWantedPearl()
    expect(wanted.bySession).toEqual({
      g1: { pearlId: "d1", creature: "lead" },
      g9: { pearlId: "d2", creature: "lead" },
    })

    // The tab that waits for a machine offers the saved copy of this pearl.
    vi.spyOn(tabs, "openWaiting").mockResolvedValueOnce(true)
    await tile(w, "d2").trigger("click")
    await flushPromises()
    expect(wanted.bySession["s 2"]).toEqual({ pearlId: "d2", creature: "lead" })

    tabs.createSession.mockRejectedValueOnce(new Error("machine away"))
    await tile(w, "d2").trigger("click")
    await flushPromises()
    expect(ElMessage.error.mock.lastCall[0]).toContain("machine away")
    expect(tile(w, "d2").attributes("disabled")).toBeUndefined()
  })
})
