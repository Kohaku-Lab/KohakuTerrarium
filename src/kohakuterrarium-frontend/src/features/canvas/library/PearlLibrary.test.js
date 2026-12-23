import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/features/canvas/store/pearlsApi", () => ({ pearlsAPI: { everywhere: vi.fn() } }))
vi.mock("element-plus", () => ({ ElMessage: { error: vi.fn() } }))

import { ElMessage } from "element-plus"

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
    expect(picture.attributes("src")).toBe("/api/sessions/s%202/artifacts/generated/%C3%BC%201.png")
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
    pearlsAPI.everywhere.mockResolvedValue(answer([made("d1", "s1")], 0, 90))
    const w = mount(PearlLibrary, { props: { query: "" } })
    await flushPromises()
    await w.find('[data-test="pearl-library-more"]').trigger("click")
    await flushPromises()
    expect(pearlsAPI.everywhere.mock.lastCall[0].limit).toBe(120)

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
    expect(w.emitted("count").at(-1)).toEqual([90])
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

    tabs.createSession.mockRejectedValueOnce(new Error("machine away"))
    await tile(w, "d2").trigger("click")
    await flushPromises()
    expect(ElMessage.error.mock.lastCall[0]).toContain("machine away")
    expect(tile(w, "d2").attributes("disabled")).toBeUndefined()
  })
})
