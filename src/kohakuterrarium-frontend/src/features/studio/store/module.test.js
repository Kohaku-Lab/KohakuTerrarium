/**
 * Module store — load / draft / dirty / save / round-trip-fallback flow.
 */

import { beforeEach, describe, expect, it, vi } from "vitest"
import { createPinia, setActivePinia } from "pinia"

vi.mock("@/features/studio/api/api", () => ({
  moduleAPI: {
    load: vi.fn(),
    save: vi.fn(),
    view: vi.fn(),
  },
}))

import { moduleAPI } from "@/features/studio/api/api"
import { useStudioWorkspaceStore } from "./workspace.js"
import { useStudioModuleStore } from "./module.js"

const FIXTURE = {
  kind: "tools",
  name: "my_tool",
  path: "modules/tools/my_tool.py",
  raw_source: "class MyTool(BaseTool):\n    ...\n",
  mode: "simple",
  form: {
    class_name: "MyTool",
    tool_name: "my_tool",
    description: "Do a thing.",
    execution_mode: "direct",
    needs_context: false,
    require_manual_read: false,
    params: [],
  },
  execute_body: 'return ToolResult(output="ok")',
  warnings: [],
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
  useStudioWorkspaceStore().root = "/ws"
  vi.clearAllMocks()
})

describe("module store — load + derived", () => {
  it("load() populates saved + draft", async () => {
    moduleAPI.load.mockResolvedValueOnce(FIXTURE)
    const s = useStudioModuleStore()
    await s.load("tools", "my_tool")
    expect(s.saved.form.tool_name).toBe("my_tool")
    expect(s.draft.form.tool_name).toBe("my_tool")
    expect(s.dirty).toBe(false)
    expect(s.mode).toBe("simple")
    expect(s.executeBody).toContain("ToolResult")
    expect(s.path).toBe("modules/tools/my_tool.py")
  })

  it("patchForm mutates draft only, flips dirty", async () => {
    moduleAPI.load.mockResolvedValueOnce(FIXTURE)
    const s = useStudioModuleStore()
    await s.load("tools", "my_tool")
    s.patchForm("description", "new")
    expect(s.draft.form.description).toBe("new")
    expect(s.saved.form.description).toBe("Do a thing.")
    expect(s.dirty).toBe(true)
  })

  it("changing the view edits nothing; setExecuteBody and setRawSource flip dirty", async () => {
    vi.useFakeTimers()
    moduleAPI.load.mockResolvedValueOnce(FIXTURE)
    const s = useStudioModuleStore()
    await s.load("tools", "my_tool")

    await s.setMode("raw")
    expect(s.mode).toBe("raw")
    expect(moduleAPI.view).not.toHaveBeenCalled()
    expect(s.dirty).toBe(false)
    vi.runAllTimers()
    expect(localStorage.length).toBe(0)

    s.setRawSource("# edited")
    expect(s.dirty).toBe(true)
    vi.runAllTimers()
    expect(localStorage.length).toBe(1)
    s.setRawSource(FIXTURE.raw_source)
    vi.runAllTimers()
    expect(localStorage.length).toBe(0)

    s.setExecuteBody("pass")
    expect(s.executeBody).toBe("pass")
    expect(s.dirty).toBe(true)
    vi.useRealTimers()
  })

  it("patchForm with undefined deletes + cascade-cleans", async () => {
    const withOptions = {
      ...FIXTURE,
      form: { ...FIXTURE.form, options: { nested: { k: 1 } } },
    }
    moduleAPI.load.mockResolvedValueOnce(withOptions)
    const s = useStudioModuleStore()
    await s.load("tools", "my_tool")
    s.patchForm("options.nested.k", undefined)
    expect(s.draft.form.options).toBeUndefined()
  })
})

describe("module store — save + discard", () => {
  it("save() replaces saved + clears dirty", async () => {
    moduleAPI.load.mockResolvedValueOnce(FIXTURE)
    const s = useStudioModuleStore()
    await s.load("tools", "my_tool")
    s.patchForm("description", "new")

    const updated = {
      ...FIXTURE,
      form: { ...FIXTURE.form, description: "new" },
      raw_source: "# updated\n",
    }
    moduleAPI.save.mockResolvedValueOnce(updated)
    const res = await s.save()

    expect(res).toEqual({ ok: true })
    expect(moduleAPI.save).toHaveBeenCalledWith("tools", "my_tool", {
      mode: "simple",
      form: expect.objectContaining({ description: "new" }),
      execute_body: expect.any(String),
      raw_source: expect.any(String),
    })
    expect(s.saved.form.description).toBe("new")
    expect(s.dirty).toBe(false)
  })

  it("a refused save keeps the view and the edits, and says why", async () => {
    moduleAPI.load.mockResolvedValueOnce(FIXTURE)
    const s = useStudioModuleStore()
    await s.load("tools", "my_tool")
    s.setExecuteBody("if x:")

    const err = Object.assign(new Error("_execute, line 1: broken"), { code: "not_python" })
    moduleAPI.save.mockRejectedValueOnce(err)
    expect((await s.save()).ok).toBe(false)
    expect([s.mode, s.executeBody, s.dirty]).toEqual(["simple", "if x:", true])
    expect(s.refusal.code).toBe("not_python")
    expect(s.error).toBeNull()
    s.setExecuteBody("if x: pass")
    expect(s.refusal).toBeNull()
  })

  it("discard() resets draft to saved", async () => {
    moduleAPI.load.mockResolvedValueOnce(FIXTURE)
    const s = useStudioModuleStore()
    await s.load("tools", "my_tool")
    s.patchForm("description", "temp")
    expect(s.dirty).toBe(true)
    s.discard()
    expect(s.dirty).toBe(false)
    expect(s.draft.form.description).toBe("Do a thing.")
  })
})

describe("module store — edits go along when the view changes", () => {
  const SOURCE = 'IMPORTS = 1\ndescription = "Do a thing."\n'
  const LINE = /description = "(.*)"/
  let disk

  /** The envelope the backend gives for `source`; no description line, no form. */
  function read(source) {
    const [, description] = LINE.exec(source) || []
    if (description === undefined)
      throw Object.assign(new Error("no class found"), { code: "roundtrip_failed" })
    return { ...FIXTURE, form: { description }, execute_body: "", raw_source: source }
  }
  function written({ mode, form, raw_source }) {
    if (mode === "raw") return raw_source
    return (raw_source || disk).replace(LINE, `description = "${form.description}"`)
  }

  async function opened() {
    const s = useStudioModuleStore()
    await s.load("tools", "my_tool")
    return s
  }

  beforeEach(() => {
    disk = SOURCE
    moduleAPI.load.mockImplementation(async () => read(disk))
    moduleAPI.view.mockImplementation(async (_kind, _name, body) => read(written(body)))
    moduleAPI.save.mockImplementation(async (_kind, _name, body) => {
      disk = written(body)
      return read(disk)
    })
  })

  it("Simple to Raw shows the source with the edits of the form", async () => {
    const s = await opened()
    s.patchForm("description", "From the form.")
    await s.setMode("raw")
    expect(s.mode).toBe("raw")
    expect(s.rawSource).toBe(SOURCE.replace("Do a thing.", "From the form."))
    expect(disk).toBe(SOURCE)
    await s.save()
    expect(disk).toBe(s.rawSource)
    expect([s.mode, s.dirty]).toEqual(["raw", false])
  })

  it("Raw to Simple reads the form, and a save keeps the source around it", async () => {
    const s = await opened()
    await s.setMode("raw")
    s.setRawSource(`${SOURCE.replace("Do a thing.", "From the source.")}MINE = 3\n`)
    await s.setMode("simple")
    expect([s.mode, s.form.description]).toEqual(["simple", "From the source."])
    s.patchForm("description", "And the form.")
    await s.save()
    expect(disk).toBe('IMPORTS = 1\ndescription = "And the form."\nMINE = 3\n')
    expect(s.dirty).toBe(false)
  })

  it("source that cannot be read stays in Raw, unchanged, with the reason", async () => {
    const s = await opened()
    await s.setMode("raw")
    s.setRawSource("nothing to see\n")
    await s.setMode("simple")
    expect([s.mode, s.rawSource]).toEqual(["raw", "nothing to see\n"])
    expect(s.refusal.message).toBe("no class found")
    s.setRawSource(SOURCE)
    await s.setMode("simple")
    expect([s.mode, s.refusal, s.dirty]).toEqual(["simple", null, false])
  })

  it("what is typed while the view changes or a save runs is not lost", async () => {
    const s = await opened()
    s.patchForm("description", "One.")
    const change = s.setMode("raw")
    s.patchForm("description", "Two.")
    await change
    expect(s.rawSource).toContain("Two.")
    const save = s.save()
    s.setRawSource(s.rawSource.replace("Two.", "Three."))
    await save
    expect(disk).toContain("Two.")
    expect(s.rawSource).toContain("Three.")
    expect(s.dirty).toBe(true)
  })

  it("a draft from earlier does not bring back source that changed on disk", async () => {
    vi.useFakeTimers()
    const s = await opened()
    s.patchForm("description", "Kept.")
    vi.runAllTimers()
    vi.useRealTimers()
    s.close()
    disk += "ADDED_BY_SOMEONE = 1\n"
    await s.load("tools", "my_tool")
    expect(s.form.description).toBe("Kept.")
    await s.save()
    expect(disk).toContain("Kept.")
    expect(disk).toContain("ADDED_BY_SOMEONE")
  })
})

describe("module store — draft persistence", () => {
  it("restores a previously-saved draft from localStorage", async () => {
    const offlineDraft = {
      ...FIXTURE,
      form: { ...FIXTURE.form, description: "offline edit" },
    }
    localStorage.setItem("studio:draft:module:/ws:tools:my_tool", JSON.stringify(offlineDraft))

    moduleAPI.load.mockResolvedValueOnce(FIXTURE)
    const s = useStudioModuleStore()
    await s.load("tools", "my_tool")

    expect(s.draft.form.description).toBe("offline edit")
    expect(s.saved.form.description).toBe("Do a thing.")
    expect(s.dirty).toBe(true)
  })

  it("drops the draft when it matches saved", async () => {
    localStorage.setItem("studio:draft:module:/ws:tools:my_tool", JSON.stringify(FIXTURE))

    moduleAPI.load.mockResolvedValueOnce(FIXTURE)
    const s = useStudioModuleStore()
    await s.load("tools", "my_tool")

    expect(s.dirty).toBe(false)
    expect(localStorage.getItem("studio:draft:module:/ws:tools:my_tool")).toBeNull()
  })
})
