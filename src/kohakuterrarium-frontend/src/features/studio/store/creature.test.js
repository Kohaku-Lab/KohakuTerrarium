/**
 * Creature store — draft / dirty / add/remove module / save flow.
 */

import { beforeEach, describe, expect, it, vi } from "vitest"
import { createPinia, setActivePinia } from "pinia"

vi.mock("@/features/studio/api/api", () => ({
  creatureAPI: {
    load: vi.fn(),
    save: vi.fn(),
  },
  validateAPI: {
    creature: vi.fn(),
  },
}))

import { creatureAPI, validateAPI } from "@/features/studio/api/api"
import { useStudioCreatureStore } from "./creature.js"

const FIXTURE = {
  name: "alpha",
  path: "/tmp/ws/creatures/alpha",
  config: {
    name: "alpha",
    version: "1.0",
    description: "a test",
    base_config: "@kt-biome/creatures/general",
    system_prompt_file: "prompts/system.md",
    tools: [
      { name: "bash", type: "builtin" },
      { name: "read", type: "builtin" },
      { name: "add_timer", type: "trigger" },
    ],
    subagents: [{ name: "explore", type: "builtin" }],
  },
  prompts: { "prompts/system.md": "# alpha\n" },
  effective: {
    model: "gpt-5.4",
    tools: ["bash", "read"],
    subagents: ["explore"],
    inheritance_chain: ["@kt-biome/creatures/general"],
  },
}

function makeLocalStorageStub() {
  const store = new Map()
  return {
    getItem: (k) => (store.has(k) ? store.get(k) : null),
    setItem: (k, v) => {
      store.set(k, String(v))
    },
    removeItem: (k) => {
      store.delete(k)
    },
    clear: () => store.clear(),
    key: (i) => Array.from(store.keys())[i] ?? null,
    get length() {
      return store.size
    },
  }
}

beforeEach(() => {
  vi.stubGlobal("localStorage", makeLocalStorageStub())
  setActivePinia(createPinia())
  vi.clearAllMocks()
})

describe("creature store — load + derived", () => {
  it("load() populates saved + draft", async () => {
    creatureAPI.load.mockResolvedValueOnce(FIXTURE)
    const s = useStudioCreatureStore()
    await s.load("alpha")
    expect(s.saved.config.name).toBe("alpha")
    expect(s.draft.config.name).toBe("alpha")
    expect(s.dirty).toBe(false)
  })

  it("an entry that is only a name can be found, changed and removed", async () => {
    const lists = {
      tools: ["read"],
      subagents: ["explore", { name: "critic" }],
      plugins: ["budget"],
      triggers: ["timer"],
    }
    creatureAPI.load.mockResolvedValueOnce({
      ...FIXTURE,
      config: { ...FIXTURE.config, ...lists },
    })
    const s = useStudioCreatureStore()
    await s.load("alpha")
    expect(s.dirty).toBe(false)
    expect(s.isWired("tool", "read")).toBe(true)
    expect(s.isWired("subagent", "explore")).toBe(true)
    expect(s.isWired("plugin", "budget")).toBe(true)
    expect(s.triggers).toEqual([{ type: "timer" }])
    s.patchEntry("subagent", "explore", "model", "m")
    expect(s.subagents).toEqual([{ name: "explore", model: "m" }, { name: "critic" }])
    s.removeModule("plugin", "budget")
    expect(s.plugins).toEqual([])
  })

  it("draft mutations do not alter saved", async () => {
    creatureAPI.load.mockResolvedValueOnce(FIXTURE)
    const s = useStudioCreatureStore()
    await s.load("alpha")
    s.patch("description", "edited")
    expect(s.draft.config.description).toBe("edited")
    expect(s.saved.config.description).toBe("a test")
    expect(s.dirty).toBe(true)
  })

  it("systemPromptText reads through the draft", async () => {
    creatureAPI.load.mockResolvedValueOnce(FIXTURE)
    const s = useStudioCreatureStore()
    await s.load("alpha")
    expect(s.systemPromptText).toBe("# alpha\n")
    s.setPromptFile("prompts/system.md", "# patched")
    expect(s.systemPromptText).toBe("# patched")
  })

  it("patch writes nested paths, auto-creating ancestors", async () => {
    creatureAPI.load.mockResolvedValueOnce(FIXTURE)
    const s = useStudioCreatureStore()
    await s.load("alpha")
    s.patch("history.embedding.provider", "model2vec")
    s.patch("history.embedding.model", "@retrieval")
    expect(s.draft.config.history.embedding.provider).toBe("model2vec")
    expect(s.draft.config.history.embedding.model).toBe("@retrieval")
  })

  it("patch(undefined) on a nested leaf cascade-deletes empty ancestors", async () => {
    creatureAPI.load.mockResolvedValueOnce(FIXTURE)
    const s = useStudioCreatureStore()
    await s.load("alpha")
    // Start with a nested history config
    s.patch("history.embedding.provider", "model2vec")
    expect(s.draft.config.history?.embedding?.provider).toBe("model2vec")
    // Clearing the only leaf should drop embedding AND history entirely
    s.patch("history.embedding.provider", undefined)
    expect(s.draft.config.history).toBeUndefined()
  })

  it("cascade-delete stops at the first non-empty ancestor", async () => {
    creatureAPI.load.mockResolvedValueOnce(FIXTURE)
    const s = useStudioCreatureStore()
    await s.load("alpha")
    s.patch("history.embedding.provider", "model2vec")
    s.patch("history.other_setting", "keep")
    s.patch("history.embedding.provider", undefined)
    // `history.embedding` was empty after provider went → dropped.
    // `history` still has other_setting → kept.
    expect(s.draft.config.history).toEqual({ other_setting: "keep" })
  })
})

describe("creature store — addModule / removeModule", () => {
  beforeEach(async () => {
    creatureAPI.load.mockResolvedValueOnce(FIXTURE)
  })

  it("adds a tool", async () => {
    const s = useStudioCreatureStore()
    await s.load("alpha")
    s.addModule("tool", "write")
    expect(s.tools.some((t) => t.name === "write" && t.type === "builtin")).toBe(true)
    expect(s.dirty).toBe(true)
  })

  it("adds a trigger into the tools list with type=trigger", async () => {
    const s = useStudioCreatureStore()
    await s.load("alpha")
    s.addModule("trigger", "add_schedule")
    const entry = s.tools.find((t) => t.name === "add_schedule")
    expect(entry).toBeTruthy()
    expect(entry.type).toBe("trigger")
  })

  it("dedupes adds — same kind + name is a no-op", async () => {
    const s = useStudioCreatureStore()
    await s.load("alpha")
    s.addModule("tool", "bash") // already present
    const count = s.tools.filter((t) => t.name === "bash").length
    expect(count).toBe(1)
  })

  it("distinguishes tool vs trigger when removing same-named", async () => {
    const s = useStudioCreatureStore()
    await s.load("alpha")
    // Fixture has `add_timer` trigger. Add a tool also named add_timer.
    s.addModule("tool", "add_timer")
    expect(s.tools.filter((t) => t.name === "add_timer").length).toBe(2)
    // Removing the tool variant only drops the builtin one.
    s.removeModule("tool", "add_timer")
    const remaining = s.tools.filter((t) => t.name === "add_timer")
    expect(remaining.length).toBe(1)
    expect(remaining[0].type).toBe("trigger")
  })

  it("removes a sub-agent", async () => {
    const s = useStudioCreatureStore()
    await s.load("alpha")
    s.removeModule("subagent", "explore")
    expect(s.subagents.some((x) => x.name === "explore")).toBe(false)
  })

  it("isWired reflects draft state", async () => {
    const s = useStudioCreatureStore()
    await s.load("alpha")
    expect(s.isWired("tool", "bash")).toBe(true)
    expect(s.isWired("tool", "write")).toBe(false)
    expect(s.isWired("trigger", "add_timer")).toBe(true)
  })

  it("toggleModule adds when absent and removes when present", async () => {
    const s = useStudioCreatureStore()
    await s.load("alpha")
    expect(s.toggleModule("tool", "write")).toBe("added")
    expect(s.isWired("tool", "write")).toBe(true)
    expect(s.toggleModule("tool", "write")).toBe("removed")
    expect(s.isWired("tool", "write")).toBe(false)
  })
})

describe("creature store — save / discard", () => {
  const models = {
    subagent_models: { explore: "fast" },
    child_models: { default: "fast", "@pkg/worker": "strong" },
  }
  beforeEach(() => {
    creatureAPI.load.mockResolvedValueOnce({ ...FIXTURE, config: { ...FIXTURE.config, ...models } })
  })

  it("save() validates then PUTs + updates saved", async () => {
    const s = useStudioCreatureStore()
    await s.load("alpha")
    s.patch("description", "edited")

    const freshCopy = {
      ...FIXTURE,
      config: { ...FIXTURE.config, ...models, description: "edited" },
    }
    const warnings = [{ code: "unused_setting", field: "subagents[0]", message: "unused" }]
    validateAPI.creature.mockResolvedValueOnce({ ok: true, errors: [], warnings })
    creatureAPI.save.mockResolvedValueOnce(freshCopy)

    const r = await s.save()
    expect(r.ok).toBe(true)
    expect(s.validationWarnings).toEqual(warnings)
    expect(validateAPI.creature).toHaveBeenCalledOnce()
    expect(creatureAPI.save).toHaveBeenCalledOnce()
    expect(creatureAPI.save.mock.calls[0][1].config).toMatchObject(models)
    expect(s.saved.config.description).toBe("edited")
    expect(s.dirty).toBe(false)
  })

  it("save() surfaces validation errors and does not PUT", async () => {
    const s = useStudioCreatureStore()
    await s.load("alpha")
    s.addModule("tool", "bogus")

    validateAPI.creature.mockResolvedValueOnce({
      ok: false,
      errors: [{ code: "unknown_builtin_tool", field: "tools[3].name" }],
    })

    const r = await s.save()
    expect(r.ok).toBe(false)
    expect(creatureAPI.save).not.toHaveBeenCalled()
    expect(s.validationErrors.length).toBe(1)
    expect(s.dirty).toBe(true)
  })

  it("a refused save says why and leaves the draft to be saved again", async () => {
    const s = useStudioCreatureStore()
    await s.load("alpha")
    s.patch("description", "edited")
    validateAPI.creature.mockResolvedValue({ ok: true })
    creatureAPI.save.mockRejectedValueOnce(new Error("in use"))
    expect((await s.save()).ok).toBe(false)
    expect(s.refusal.message).toBe("in use")
    expect(s.error).toBeNull()
    expect(s.draft.config.description).toBe("edited")

    creatureAPI.save.mockImplementationOnce(async (_name, sent) => ({ ...FIXTURE, ...sent }))
    expect((await s.save()).ok).toBe(true)
    expect(s.refusal).toBeNull()
    expect(s.dirty).toBe(false)
  })

  it("what is typed while a save runs stays, unsaved", async () => {
    const s = useStudioCreatureStore()
    await s.load("alpha")
    s.patch("description", "first")
    validateAPI.creature.mockResolvedValue({ ok: true })
    creatureAPI.save.mockImplementationOnce(async (_name, sent) => {
      s.patch("description", "second")
      return { ...FIXTURE, ...sent }
    })
    await s.save()
    expect(s.saved.config.description).toBe("first")
    expect(s.draft.config.description).toBe("second")
    expect(s.dirty).toBe(true)
  })

  it("discard() resets draft to saved", async () => {
    const s = useStudioCreatureStore()
    await s.load("alpha")
    s.patch("description", "scratch")
    expect(s.dirty).toBe(true)
    s.discard()
    expect(s.dirty).toBe(false)
    expect(s.draft.config.description).toBe("a test")
  })
})

describe("creature store — local draft autosave", () => {
  it("restore local draft when it differs from saved", async () => {
    // Seed a stale local draft
    const local = JSON.parse(JSON.stringify(FIXTURE))
    local.config.description = "from localStorage"
    localStorage.setItem("studio:draft:creature:alpha", JSON.stringify(local))

    creatureAPI.load.mockResolvedValueOnce(FIXTURE)
    const s = useStudioCreatureStore()
    await s.load("alpha")
    expect(s.draft.config.description).toBe("from localStorage")
    expect(s.dirty).toBe(true)
  })

  it("ignores local draft that matches saved (cleans up)", async () => {
    const local = JSON.parse(JSON.stringify(FIXTURE))
    localStorage.setItem("studio:draft:creature:alpha", JSON.stringify(local))

    creatureAPI.load.mockResolvedValueOnce(FIXTURE)
    const s = useStudioCreatureStore()
    await s.load("alpha")
    expect(s.draft.config.description).toBe("a test")
    expect(s.dirty).toBe(false)
    expect(localStorage.getItem("studio:draft:creature:alpha")).toBeNull()
  })

  it("keeps the drafts of two creatures of one name apart", async () => {
    const copy = { ...FIXTURE, path: "/home/me/creatures/alpha" }
    const s = useStudioCreatureStore()
    s.leaveDraft(copy.path, { ...copy, config: { ...copy.config, description: "mine" } })

    creatureAPI.load.mockResolvedValueOnce(FIXTURE)
    await s.load("alpha")
    expect(s.draft.config.description).toBe("a test")

    creatureAPI.load.mockResolvedValueOnce(copy)
    await s.load("alpha")
    expect(s.draft.config.description).toBe("mine")
    s.discard()

    creatureAPI.load.mockResolvedValueOnce(copy)
    await s.load("alpha")
    expect(s.dirty).toBe(false)
  })
})
