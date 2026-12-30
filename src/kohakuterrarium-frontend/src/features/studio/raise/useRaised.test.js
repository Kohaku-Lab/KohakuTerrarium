import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { createPinia, setActivePinia } from "pinia"
import { flushPromises, mount } from "@vue/test-utils"

import { useAutosave } from "@/features/studio/design/useAutosave"
import { creatureAPI, raiseAPI, validateAPI } from "@/features/studio/store/api"
import { useStudioCatalogStore } from "@/features/studio/store/catalog"
import { useStudioCreatureStore } from "@/features/studio/store/creature"
import { useStudioWorkspaceStore } from "@/features/studio/store/workspace"

import { useRaised } from "./useRaised"

/** The server: the files of one creature, and the state of them that `look` tells. */
const disk = { description: "", files: "1", moved: "", trial: {}, keeper: {} }

function written(description) {
  disk.description = description
  disk.files += "+"
}

const asked = () => {
  if (disk.moved) return Promise.resolve({ moved_to: disk.moved })
  const talk = { exists: false, session_id: "", busy: false, asks: false }
  return Promise.resolve({
    files: disk.files,
    trial: { ...talk, ...disk.trial },
    keeper: { ...talk, ...disk.keeper },
  })
}

async function open(moved = () => {}) {
  let raised
  mount({
    setup() {
      raised = useRaised(() => "tea", { moved })
      return () => null
    },
  })
  await raised.reload()
  await flushPromises()
  return raised
}

/** The page looks by itself every two seconds; here at once. */
async function look(raised) {
  await raised.look()
  await flushPromises()
}

beforeEach(() => {
  setActivePinia(createPinia())
  Object.assign(disk, { description: "Brews.", files: "1", moved: "", trial: {}, keeper: {} })
  disk.prompts = {}
  vi.spyOn(raiseAPI, "look").mockImplementation(asked)
  vi.spyOn(creatureAPI, "load").mockImplementation(async () => ({
    name: "tea",
    path: "C:\\work\\creatures\\tea",
    config: { name: "tea", description: disk.description },
    prompts: { ...disk.prompts },
  }))
  vi.spyOn(useStudioWorkspaceStore(), "refresh").mockResolvedValue()
  vi.spyOn(useStudioCatalogStore(), "fetchAll").mockResolvedValue()
})

describe("the page of a creature whose files others change too", () => {
  it("shows what the keeper wrote", async () => {
    const raised = await open()
    written("Brews and tells the time.")
    await look(raised)
    expect(useStudioCreatureStore().config.description).toBe("Brews and tells the time.")
    expect(raised.differs.value).toBe(false)
  })

  it("shows what the keeper wrote while the page opened", async () => {
    let answer
    raiseAPI.look.mockImplementationOnce(() => new Promise((done) => (answer = done)))
    await open()
    written("Brews and sings.")
    answer(await asked())
    await flushPromises()
    expect(useStudioCreatureStore().config.description).toBe("Brews and sings.")
  })

  it("asks again for files that it could not read", async () => {
    const raised = await open()
    written("Brews and dances.")
    creatureAPI.load.mockRejectedValueOnce(new Error("Failed to fetch"))
    await look(raised)
    expect(useStudioCreatureStore().config.description).toBe("Brews.")
    await look(raised)
    expect(useStudioCreatureStore().config.description).toBe("Brews and dances.")
  })

  it("keeps what the user typed until they take the files", async () => {
    const raised = await open()
    const creature = useStudioCreatureStore()
    creature.patch("description", "Mine.")
    written("Theirs.")
    await look(raised)
    expect(raised.differs.value).toBe(true)
    expect(creature.config.description).toBe("Mine.")

    await raised.takeFiles()
    expect(raised.differs.value).toBe(false)
    expect(creature.config.description).toBe("Theirs.")
  })

  it("goes on under the new name with what is typed, and is never empty", async () => {
    const creature = useStudioCreatureStore()
    const seen = []
    const moved = vi.fn(() => seen.push([creature.name, creature.config.description]))
    const raised = await open(moved)
    creature.patch("description", "Mine.")
    const stop = creature.$subscribe(() => seen.push(!!creature.saved), { flush: "sync" })
    disk.moved = "tea-timer"
    creatureAPI.load.mockResolvedValue({
      name: "tea-timer",
      path: "C:\\work\\creatures\\tea-timer",
      config: { name: "tea-timer", description: "Brews." },
      prompts: {},
    })
    // Two looks may hear of it before the page is there.
    await Promise.all([look(raised), look(raised)])
    stop()
    expect(moved.mock.calls).toEqual([["tea-timer"]])
    expect(seen).toContainEqual(["tea-timer", "Mine."])
    expect(seen).not.toContain(false)
  })
})

describe("what is typed before the page hears of the new name", () => {
  it("is not written into a second creature under the old one", async () => {
    const creature = useStudioCreatureStore()
    const raised = await open()
    const save = vi.spyOn(creatureAPI, "save").mockResolvedValue({})
    vi.spyOn(validateAPI, "creature").mockResolvedValue({ ok: true })
    disk.moved = "tea-timer"
    creatureAPI.load.mockImplementation(async (name) => {
      if (name === "tea") throw Object.assign(new Error("tea"), { status: 404 })
      const path = "C:\\work\\creatures\\tea-timer"
      return { name, path, config: { name, description: "Brews." }, prompts: {} }
    })
    creature.patch("description", "Mine.")
    expect(await raised.save()).toBe(false)
    await flushPromises()
    expect(save).not.toHaveBeenCalled()
    expect([creature.name, creature.config.description, creature.dirty]).toEqual([
      "tea-timer",
      "Mine.",
      true,
    ])
  })
})

describe("a save that is not answered", () => {
  /** The page as it saves by itself; `answers` are what the server does with each save. */
  async function saving(...answers) {
    vi.useFakeTimers()
    vi.spyOn(validateAPI, "creature").mockResolvedValue({ ok: true })
    vi.spyOn(creatureAPI, "save").mockImplementation(async (name, { config, prompts }) => {
      const answer = answers.shift() || {}
      if (answer.written !== false) written(config.description)
      if (answer.fails) throw answer.fails
      return { name, path: "C:\\work\\creatures\\tea", config, prompts }
    })
    let raised
    mount({
      setup() {
        raised = useRaised(() => "tea", { moved: () => {} })
        useAutosave(raised)
        return () => null
      },
    })
    await raised.reload()
    return { raised, creature: useStudioCreatureStore() }
  }
  afterEach(() => vi.useRealTimers())
  const lost = new Error("Network Error")

  it.each([
    ["changed further", "Second.", "Second."],
    ["changed back", "Brews.", "Brews."],
    ["left as it is", "First.", "First."],
  ])("and was written is no change of others, when the user has it %s", async (_, then, kept) => {
    const { raised, creature } = await saving({ fails: lost })
    creature.patch("description", "First.")
    await vi.advanceTimersByTimeAsync(1000)
    expect([creature.refusal?.message, disk.description]).toEqual(["Network Error", "First."])
    creature.patch("description", then)
    await vi.advanceTimersByTimeAsync(9000)
    expect(raised.differs.value).toBe(false)
    expect([creature.config.description, disk.description]).toEqual([kept, kept])
    expect([creature.dirty, creature.refusal]).toEqual([false, null])
  })

  it("is begun anew when the keeper wrote while the page was saving", async () => {
    const changed = Object.assign(new Error(), { status: 409, code: "changed_meanwhile" })
    const { raised, creature } = await saving({ fails: changed, written: false })
    vi.spyOn(validateAPI, "creature").mockImplementationOnce(async () => {
      disk.prompts = { "prompts/system.md": "Theirs." }
      return { ok: true }
    })
    creature.patch("description", "Mine.")
    await vi.advanceTimersByTimeAsync(750)
    expect([disk.description, creature.prompts]).toEqual(["Mine.", disk.prompts])
    expect([raised.differs.value, creature.dirty, creature.refusal]).toEqual([false, false, null])
  })

  it("still asks when others changed the same thing after it", async () => {
    const { raised, creature } = await saving({ fails: lost })
    creature.patch("description", "First.")
    await vi.advanceTimersByTimeAsync(1000)
    written("Theirs.")
    creature.patch("description", "Second.")
    await vi.advanceTimersByTimeAsync(9000)
    expect([raised.differs.value, disk.description]).toEqual([true, "Theirs."])
  })

  it.each([
    ["could not write", 500, "Mine."],
    ["does not take", 400, "Brews."],
  ])("is tried again by itself for what the server %s: %i", async (_, status, there) => {
    const fails = Object.assign(new Error("config.yaml"), { status })
    const { creature } = await saving({ fails, written: false })
    creature.patch("description", "Mine.")
    await vi.advanceTimersByTimeAsync(9000)
    expect(disk.description).toBe(there)
    expect(!!creature.refusal).toBe(there !== "Mine.")
  })
})

describe("a creature that goes on as a copy in another folder", () => {
  it("has what was typed until then, and nothing is written into its namesake there", async () => {
    const raised = await open()
    const creature = useStudioCreatureStore()
    const wrote = []
    vi.spyOn(validateAPI, "creature").mockResolvedValue({ ok: true })
    vi.spyOn(creatureAPI, "save").mockImplementation(async (name, body) => {
      wrote.push([name, body.config.description])
      return { ...copy, config: body.config }
    })
    const copy = {
      name: "tea-2",
      path: "C:\\mine\\creatures\\tea-2",
      config: { name: "tea-2", description: "Brews.", base_config: "../../work" },
      prompts: {},
    }
    let opened
    const goesOn = raised.goOnAsCopy(() => new Promise((done) => (opened = () => done(copy))))
    await flushPromises()
    creature.patch("description", "Mine.")
    const saved = raised.save()
    await flushPromises()
    expect(wrote).toEqual([])

    creatureAPI.load.mockResolvedValue(copy)
    opened()
    await goesOn
    expect(creature.config).toEqual({ ...copy.config, description: "Mine." })
    expect(await saved).toBe(true)
    expect(wrote).toEqual([["tea-2", "Mine."]])
  })
})

describe("the side that a creature opens at", () => {
  const there = { exists: true }
  it.each([
    ["the last one", {}, {}, "try"],
    [
      "where the keeper waits for the user",
      { ...there, busy: true },
      { ...there, asks: true },
      "build",
    ],
    [
      "where the trial waits for the user",
      { ...there, asks: true },
      { ...there, busy: true },
      "try",
    ],
    ["where the keeper works", there, { ...there, busy: true }, "build"],
  ])("is %s", async (_, trial, keeper, side) => {
    const before = await open()
    before.show("try")
    Object.assign(disk, { trial, keeper })
    expect((await open()).side.value).toBe(side)
  })
})

describe("two generations side by side", () => {
  const pair = { sides: [{ generation: "0002" }, { generation: "0003" }] }

  it("are the one before and the present one, and stay when an older look answers late", async () => {
    vi.spyOn(raiseAPI, "generations").mockResolvedValue({
      generations: [
        { id: "0003", now: true },
        { id: "0002", now: false },
        { id: "0001", now: false },
      ],
      said: [],
    })
    const compare = vi
      .spyOn(raiseAPI, "compare")
      .mockImplementation(async () => ({ ...(await asked()), compared: pair }))
    const raised = await open()
    let late
    raiseAPI.look.mockImplementationOnce(() => new Promise((done) => (late = done)))
    const looking = raised.look()
    await raised.compare()
    late(await asked())
    await looking
    expect(compare.mock.calls).toEqual([["tea", "0002", "", ""]])
    expect(raised.state.value.compared).toEqual(pair)
  })

  it("that do not load leave the page as it was, with the reason", async () => {
    vi.spyOn(raiseAPI, "compare").mockRejectedValue(new Error("No such model"))
    const raised = await open()
    await raised.compare("0001", "0002")
    expect(raised.state.value.compared).toBeFalsy()
    expect([raised.errors.trial, raised.busy.value]).toEqual(["No such model", false])
  })

  // Fault: the answer is lost while a phone sleeps, and the reason stays over the conversation.
  it("that comes by itself takes the reason away", async () => {
    vi.spyOn(raiseAPI, "open").mockRejectedValue(new Error("No answer"))
    const raised = await open()
    await raised.open("trial")
    expect(raised.errors.trial).toBe("No answer")
    disk.trial = { exists: true, session_id: "s1" }
    await look(raised)
    expect(raised.errors.trial).toBe("")
  })
})
