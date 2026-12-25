import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/features/canvas/store/pearlsApi", () => ({
  pearlsAPI: { session: vi.fn(), list: vi.fn(), restore: vi.fn() },
}))

import { pearlKey, usePearlStore } from "./pearls.js"
import { pearlsAPI } from "@/features/canvas/store/pearlsApi"

const scope = { session: "g1", creature: "c1" }
const version = (number, ids = [`v${number}`]) => ({ version_id: ids.at(-1), ids, number })
const pearl = (...versions) => ({ pearl_id: "w1", kind: "page", title: "Plan", versions })
const answer = (...versions) => ({ recorded: true, pearls: [pearl(...versions)] })

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
  vi.resetAllMocks()
})

describe("pearl store", () => {
  it("lists pearls with their creature, and finds a version by any id it had", async () => {
    pearlsAPI.list.mockResolvedValue(answer(version(1, ["e_1", "v1"]), version(2)))
    const store = usePearlStore(null)
    await store.load("alice", scope, { 1: 2 })
    expect(pearlsAPI.list).toHaveBeenCalledWith(scope, { 1: 2 })
    const found = store.find("alice", "w1")
    expect(found).toMatchObject({ key: "pearl:alice:w1", creature: "alice", scope })
    expect(found.latest.number).toBe(2)
    expect(store.versionOf(found, "e_1").number).toBe(1)
    expect(store.versionOf(found, "gone").number).toBe(2)
    expect(store.find("bob", "w1")).toBe(null)
    store.keepOnly(["bob"])
    expect(store.pearls).toEqual([])
  })

  it("drops an answer a later request overtook, and keeps the list when one fails", async () => {
    const waiting = []
    pearlsAPI.list.mockImplementation(() => new Promise((resolve) => waiting.push(resolve)))
    const store = usePearlStore(null)
    const slow = store.load("alice", scope)
    const quick = store.load("alice", scope)
    waiting[1](answer(version(1), version(2)))
    waiting[0](answer(version(1)))
    await Promise.all([slow, quick])
    expect(store.find("alice", "w1").versions).toHaveLength(2)

    pearlsAPI.list.mockRejectedValue(new Error("stopped"))
    await store.load("alice", scope)
    expect(store.find("alice", "w1").versions).toHaveLength(2)
    await store.load("bob", scope)
    expect(store.recorded("bob")).toBe(false)
  })

  it("asks alone for a creature the answer for the session leaves out", async () => {
    pearlsAPI.session.mockResolvedValue({ c1: answer(version(1)) })
    pearlsAPI.list.mockResolvedValue(answer(version(1), version(2)))
    const store = usePearlStore(null)
    const both = [
      { name: "alice", id: "c1" },
      { name: "bob", id: "c2" },
    ]
    await store.loadSession("g1", both)
    expect(pearlsAPI.list.mock.calls).toEqual([[{ session: "g1", creature: "c2" }, null]])
    expect(store.find("alice", "w1").scope).toEqual(scope)
    expect(store.find("bob", "w1").versions).toHaveLength(2)

    // An older server does not know the request at all.
    pearlsAPI.session.mockRejectedValue(new Error("404"))
    await store.loadSession("g1", both)
    expect(store.find("alice", "w1").versions).toHaveLength(2)
  })

  it("keeps what the user writes over a reload, until it is saved or dropped", () => {
    const again = () => {
      setActivePinia(createPinia())
      return usePearlStore("view-d")
    }
    const draft = { basedOn: "v1", title: "Plan", content: "one" }
    usePearlStore("view-d").setDraft("pearl:alice:w1", draft)
    usePearlStore("view-d").setDraft("pearl:alice:w1", { content: "two" })
    expect(again().drafts).toEqual({ "pearl:alice:w1": { ...draft, content: "two" } })
    expect(usePearlStore("view-d").draftsAreKept()).toBe(true)
    expect(usePearlStore("view-e").drafts).toEqual({})
    usePearlStore("view-d").setDraft("pearl:alice:w1", null)
    expect(again().drafts).toEqual({})
    localStorage.setItem("kt.v2.canvas.drafts.view-d", '{"pearl:alice:w1": 3}')
    expect(again().drafts).toEqual({})
  })

  it("keeps the list, the draft and the choice of a creature that gets another name", async () => {
    pearlsAPI.list.mockResolvedValue(answer(version(1)))
    const store = usePearlStore(null)
    await store.load("alice", scope)
    store.setDraft(pearlKey("alice", "w1"), { version: "v1", content: "mine" })
    store.select(pearlKey("alice", "w1"))
    store.renameCreature("alice", "anna")
    expect(store.pearls.map((one) => one.key)).toEqual(["pearl:anna:w1"])
    expect(store.activeKey).toBe("pearl:anna:w1")
    expect(store.drafts["pearl:anna:w1"]).toMatchObject({ content: "mine" })
    expect(store.drafts["pearl:alice:w1"]).toBeUndefined()
  })

  it("follows the restored version, and remembers what was open for this view", async () => {
    pearlsAPI.list.mockResolvedValue(answer(version(1), version(2)))
    pearlsAPI.restore.mockResolvedValue(answer(version(1), version(2), version(3)))
    const store = usePearlStore("view-a")
    await store.load("alice", scope)
    store.select(pearlKey("alice", "w1"), "v1")
    store.setOpen(true)
    expect(JSON.parse(localStorage.getItem("kt.v2.canvas.view-a"))).toEqual({
      key: "pearl:alice:w1",
      version: "v1",
      open: true,
    })

    await store.restore(store.find("alice", "w1"), "v1")
    expect(pearlsAPI.restore).toHaveBeenCalledWith(scope, "w1", "v1")
    expect(store.find("alice", "w1").latest.number).toBe(3)
    expect(store.activeVersion).toBe("")

    setActivePinia(createPinia())
    const reloaded = usePearlStore("view-a")
    expect([reloaded.activeKey, reloaded.open]).toEqual(["pearl:alice:w1", true])
    expect(usePearlStore("view-b").activeKey).toBe("")
  })
})
