import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, onTestFinished, vi } from "vitest"

vi.mock("@/features/canvas/store/pearlsApi", () => ({
  pearlsAPI: { list: vi.fn(), save: vi.fn(), make: vi.fn(), version: vi.fn() },
}))
vi.mock("@/platform/api/api", () => ({
  default: {},
  sessionAPI: { getActive: vi.fn(), getAway: vi.fn(), describeDeletion: vi.fn() },
  settingsAPI: {},
  agentAPI: {},
  terrariumAPI: {},
}))

import { useNotificationsStore } from "@/features/attention/store/notifications"
import { usePearlStore } from "@/features/canvas/store/pearls"
import { pearlsAPI } from "@/features/canvas/store/pearlsApi"
import { deliverTexts } from "@/features/canvas/waiting/deliver"
import { readTexts, waitingTexts } from "@/features/canvas/waiting/waitingTexts"
import { sessionAPI } from "@/platform/api/api"

const KEY = "pearl:alice:w1"
const fails = (status, detail = "") =>
  Object.assign(new Error("failed"), { response: { status, data: { detail } } })

/** A server with one pearl of alice; `texts` are its versions, all of `by`. */
let server
const listed = () => ({
  recorded: true,
  pearls: Object.entries(server.pearls).map(([id, { kind, title, texts, by }]) => ({
    pearl_id: id,
    kind,
    title,
    versions: texts.map((_, i) => ({ version_id: `${id}-${i}`, ids: [`${id}-${i}`], number: i + 1, made_by: by })), // prettier-ignore
  })),
})

let session
let count = 0
beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
  vi.resetAllMocks()
  vi.useFakeTimers()
  onTestFinished(() => vi.useRealTimers())
  session = `g${++count}`
  server = { pearls: { w1: { kind: "doc", title: "Plan", texts: ["old"], by: "user" } } }
  sessionAPI.getActive.mockImplementation(async (id) => ({
    session_id: id,
    creatures: [{ name: "alice", creature_id: "c1", running: true }],
  }))
  pearlsAPI.list.mockImplementation(async () => listed())
  pearlsAPI.version.mockImplementation(async (_, id, version) => ({
    text: server.pearls[id].texts[Number(version.split("-")[1])],
  }))
  pearlsAPI.save.mockImplementation(async (_, id, { based_on: basedOn, content }) => {
    const pearl = server.pearls[id]
    if (!pearl) throw fails(404)
    if (basedOn !== `${id}-${pearl.texts.length - 1}`) throw fails(409)
    pearl.texts.push(content)
    return listed()
  })
  pearlsAPI.make.mockImplementation(async (_, { kind, title, content }) => {
    const id = `n${Object.keys(server.pearls).length}`
    server.pearls[id] = { kind, title, texts: [content], by: "user" }
    return { ...listed(), pearl_id: id }
  })
})

const write = (more = {}) =>
  usePearlStore(session).setDraft(KEY, {
    basedOn: "w1-0",
    kind: "doc",
    title: "Plan",
    content: "mine",
    waits: true,
    ...more,
  })

async function look() {
  const done = deliverTexts(waitingTexts())
  await vi.advanceTimersByTimeAsync(300)
  await done
}
const kept = () => readTexts(session)[KEY]
const texts = () => Object.values(server.pearls).flatMap((pearl) => pearl.texts)
const notices = () => useNotificationsStore().toasts

describe("a text that waited for its machine", () => {
  it("is saved once although no view of its session is open", async () => {
    write()
    await look()
    await look()
    expect(texts()).toEqual(["old", "mine"])
    expect([kept(), notices()]).toEqual([undefined, []])
  })

  it.each([200, 423])("is saved in its session while that is stopped: %s", async (first) => {
    write()
    sessionAPI.getActive.mockRejectedValue(fails(404))
    sessionAPI.getAway.mockRejectedValue(fails(404))
    sessionAPI.describeDeletion.mockResolvedValue({})
    // Another program has it open for a while.
    if (first !== 200) pearlsAPI.save.mockRejectedValueOnce(fails(first))
    await look()
    await look()
    const names = { session, creature: "alice", pearl: "w1" }
    expect(pearlsAPI.save).toHaveBeenCalledWith(names, "w1", expect.anything())
    expect(texts()).toEqual(["old", "mine"])
    expect([kept(), notices()]).toEqual([undefined, []])
  })

  it("is not saved again when the answer to the save was lost", async () => {
    write()
    const save = pearlsAPI.save.getMockImplementation()
    pearlsAPI.save.mockImplementationOnce(async (...asked) => {
      await save(...asked)
      throw new Error("Network Error")
    })
    await look()
    expect(kept()).toMatchObject({ content: "mine", waits: true })
    await look()
    expect(texts()).toEqual(["old", "mine"])
    expect([kept(), notices()]).toEqual([undefined, []])
  })

  it("stays with the user when the creature wrote a newer version", async () => {
    write()
    server.pearls.w1 = { kind: "doc", title: "Plan", texts: ["old", "hers"], by: "creature" }
    await look()
    await look()
    expect(texts()).toEqual(["old", "hers"])
    expect(kept()).toMatchObject({ content: "mine", waits: false })
    expect(notices()).toHaveLength(1)
  })

  it("becomes one new pearl when its own was deleted, also after a lost answer", async () => {
    write()
    server.pearls = {}
    const make = pearlsAPI.make.getMockImplementation()
    pearlsAPI.make.mockImplementationOnce(async (...asked) => {
      await make(...asked)
      throw new Error("Network Error")
    })
    await look()
    expect(kept()).toMatchObject({ content: "mine", waits: true })
    await look()
    expect(texts()).toEqual(["mine"])
    expect(kept()).toBe(undefined)
    expect(notices()).toHaveLength(1)
  })

  it("goes on in the new pearl when the user writes on while it is made", async () => {
    write()
    server.pearls = {}
    const make = pearlsAPI.make.getMockImplementation()
    pearlsAPI.make.mockImplementationOnce(async (...asked) => {
      usePearlStore(session).setDraft(KEY, { content: "mine, longer", waits: false })
      return make(...asked)
    })
    await look()
    expect(texts()).toEqual(["mine"])
    const longer = { basedOn: "n0-0", content: "mine, longer", waits: false }
    expect(readTexts(session)).toEqual({ "pearl:alice:n0": expect.objectContaining(longer) })
  })

  it("is left to the window that is saving it", async () => {
    write()
    const other = { [`${session} ${KEY}`]: { by: "another window", at: Date.now() } }
    localStorage.setItem("kt.canvas.saving", JSON.stringify(other))
    await look()
    expect([texts(), kept().waits]).toEqual([["old"], true])
    // That window was closed before it was done.
    vi.advanceTimersByTime(120000)
    await look()
    expect(texts()).toEqual(["old", "mine"])
  })

  it.each([
    ["the machine is away", 404, { session_id: "x", creatures: [] }, {}, 0],
    ["the server does not answer", 503, null, {}, 0],
    ["the session is deleted", 404, null, null, 1],
  ])("is kept, and told where it cannot arrive: %s", async (_, active, away, saved, told) => {
    write()
    const answer = (value) => (value ? async () => value : async () => Promise.reject(fails(404)))
    sessionAPI.getActive.mockRejectedValue(fails(active))
    sessionAPI.getAway.mockImplementation(answer(away))
    sessionAPI.describeDeletion.mockImplementation(answer(saved))
    for (let i = 0; i < 3; i++) {
      await look()
      vi.advanceTimersByTime(15000)
    }
    expect(notices()).toHaveLength(told)
    expect(kept()).toMatchObject({ content: "mine", waits: true })
    if (saved || active !== 404) return
    notices()[0].actions[1].run()
    expect(kept()).toBe(undefined)
  })

  it("is not looked for on another host or account", () => {
    write()
    const key = `kt.v2.canvas.drafts.${session}`
    const other = localStorage.getItem(key).replace("_same_origin:__anonymous__", "work:alice")
    localStorage.setItem(key, other)
    expect(waitingTexts()).toEqual({})
  })
})

describe("two windows with the same text", () => {
  const storage = (oldValue) => {
    const key = `kt.v2.canvas.drafts.${session}`
    window.dispatchEvent(new StorageEvent("storage", { key, oldValue }))
  }

  it("agree once one of them saved it, unless the other wrote on", () => {
    write()
    const key = `kt.v2.canvas.drafts.${session}`
    const before = localStorage.getItem(key)
    localStorage.removeItem(key)
    storage(before)
    expect(usePearlStore(session).drafts).toEqual({})

    write()
    usePearlStore(session).setDraft(KEY, { content: "mine, longer" })
    localStorage.removeItem(key)
    storage(before)
    expect(usePearlStore(session).drafts[KEY].content).toBe("mine, longer")
  })
})
