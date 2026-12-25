import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { defineComponent, h } from "vue"

import { provideFileLinks } from "@/features/chat/markdown/fileLinks.js"
import { provideScreenLink } from "./screen/screenLink.js"
import { toolArgPieces } from "./toolArgs.js"
import ToolCallBlock from "./ToolCallBlock.vue"

const text = (call) =>
  toolArgPieces(call)
    .map((p) => p.text)
    .join("")
    .trim()
const file = (call) => toolArgPieces(call).find((p) => p.file)?.file || null

describe("toolArgPieces", () => {
  it("keeps the summary text and marks the file", () => {
    const call = { name: "read", args: { path: "src/a b.py", offset: 19, limit: 5 } }
    expect(text(call)).toBe("src/a b.py offset=19 limit=5")
    expect(file(call)).toEqual({ path: "src/a b.py", line: 19, endLine: 23 })
  })

  it("keeps the whole path behind a shortened one, and reads JSON arguments", () => {
    const path = `${"deep/".repeat(50)}x.py`
    expect(text({ name: "edit", args: { path } })).toBe(`${path.slice(0, 200)}...`)
    expect(file({ name: "edit", args: { path } }).path).toBe(path)
    expect(
      file({ name: "write", args: JSON.stringify({ file_path: "src/b.ts", content: "" }) }).path,
    ).toBe("src/b.ts")
  })

  it("puts what the call is about first and without its name, whatever the order of the arguments", () => {
    const edits = [{ old: "a", new: "b" }]
    // What a tool changes stands below its line, which names only the file.
    for (const args of [
      { edits, path: "a.py" },
      { content: "x = 1", path: "a.py" },
    ]) {
      expect(text({ name: "multi_edit", args })).toBe("a.py")
      expect(text({ name: "write", args: JSON.stringify(args) })).toBe("a.py")
    }
    expect(text({ name: "bash", args: { timeout: 9, command: "ls" } })).toMatch(/^ls timeout=9$/)
    expect(text({ name: "grep", args: { path: "src", pattern: "low" } })).toBe("low path=src")
  })

  it.each([
    [
      "group_add_node",
      { config_path: "@a/creatures/general", task: "Write the texts", name: "writer" },
      "writer · Write the texts config_path=@a/creatures/general",
    ],
    ["group_add_node", { config_path: "./tester" }, "config_path=./tester"],
    ["group_send", { message: "Is it ready?", to: "writer" }, "writer · Is it ready?"],
    ["group_channel", { channel: "shop", action: "create" }, "create shop"],
    ["group_control_node", { creature_id: "writer", action: "pause" }, "pause writer"],
  ])("says a call of %s as one reads it, live and saved", (name, args, said) => {
    expect(text({ name, args })).toBe(said)
    expect(text({ name, args: JSON.stringify(args) })).toBe(said)
  })

  it("names only what a tool with its own card made", () => {
    const html = "<h1>x</h1>"
    expect(text({ name: "show_app", args: { title: "Plan", html } })).toBe("Plan")
    expect(text({ name: "show_app", args: JSON.stringify({ title: "Plan", html }) })).toBe("Plan")
    expect(text({ name: "show_app", args: '{"title": "Pl' })).toBe("")
    const made = { action: "make", kind: "page", title: "Plan", content: html }
    expect(text({ name: "canvas", args: made })).toBe("Plan")
    // Beside its card the title is not said again.
    const row = (status, carded = true) =>
      toolArgPieces({ name: "canvas", args: { ...made, path: "a.html" }, status }, { carded })
        .map((piece) => piece.text)
        .join("")
        .trim()
    expect(row("done")).toBe("a.html")
    for (const said of [row("running"), row("error"), row("done", false)])
      expect(said).toBe("Plan path=a.html")
    expect(text({ name: "canvas_image", args: { path: "a.png" } })).toBe("a.png")
  })

  it("links no folder, pattern, share or partial JSON", () => {
    expect(file({ name: "tree", args: { path: "src" } })).toBe(null)
    expect(file({ name: "grep", args: { pattern: "a.py", path: "." } })).toBe(null)
    expect(file({ name: "read", args: { path: "\\\\evil\\share\\a.png" } })).toBe(null)
    expect(file({ name: "read", args: { path: "file:///etc/passwd" } })).toBe(null)
    expect(text({ name: "read", args: '{"path": "src/a' })).toBe('{"path": "src/a')
    expect(file({ name: "read", args: { path: "bin/run" } }).path).toBe("bin/run")
  })
})

describe("tool header", () => {
  beforeEach(() => setActivePinia(createPinia()))
  const block = (open) =>
    mount(
      defineComponent({
        setup() {
          if (open) provideFileLinks(open)
          return () =>
            h(ToolCallBlock, {
              tc: {
                id: "1",
                kind: "tool",
                name: "read",
                status: "done",
                args: { path: "src/a.py" },
                result: "x",
              },
              onToggle: toggled,
            })
        },
      }),
    )
  const toggled = vi.fn()

  it("opens the file without unfolding the block", async () => {
    const open = vi.fn()
    const link = block(open).get("[data-testid=tool-file-link]")
    await link.trigger("click")
    await link.trigger("keydown", { key: "Enter" })
    expect(open).toHaveBeenCalledTimes(2)
    expect(open).toHaveBeenLastCalledWith({ path: "src/a.py", line: null, endLine: null })
    expect(toggled).not.toHaveBeenCalled()
  })

  it("shows plain text where the host opens no files", () => {
    const w = block(null)
    expect(w.find("[data-testid=tool-file-link]").exists()).toBe(false)
    expect(w.text()).toContain("src/a.py")
  })
})

describe("a call at a creature's screen", () => {
  const steps = [
    { do: "click", x: 1, y: 2 },
    { do: "type", text: "hi" },
  ]
  const call = { name: "computer_do", args: { steps }, status: "done" }

  it("says what the steps do, and shows other lists as JSON", () => {
    expect(text(call).trim()).toBe("click, type")
    expect(text({ ...call, args: JSON.stringify({ steps }) }).trim()).toBe("click, type")
    const work = [
      { do: "open", text: "blender" },
      { do: "wait", ms: 500 },
      { do: "key", keys: "ctrl+r" },
      { do: "click", text: "Render" },
      { do: "run", code: "ls /work\ndate" },
    ]
    const args = { on_new_window: "go", steps: work }
    // nothing that only waits, and what it does before how
    expect(text({ ...call, args }).trim()).toBe(
      "open blender, key ctrl+r, click “Render”, run ls /work on_new_window=go",
    )
    expect(text({ ...call, args: { steps: [{ do: "wait", ms: 9 }] } }).trim()).toBe("wait")
    const actions = [{ kind: "click", ref: "e5" }, { kind: "press" }]
    // some models send the list as text
    for (const list of [actions, JSON.stringify(actions)])
      expect(text({ name: "browser_act[a1b2c3]", args: { actions: list } }).trim()).toBe(
        "click, press",
      )
    expect(text({ name: "other", args: { region: [0, 60] } }).trim()).toBe("region=[0,60]")
  })

  it("leads to its screen where the host shows one", async () => {
    const block = (open, tc) =>
      mount(
        defineComponent({
          setup() {
            provideScreenLink(open && { open, pathOf: (place) => `/ws/${place}` })
            return () => h(ToolCallBlock, { tc })
          },
        }),
      ).find("[data-testid=tool-screen]")
    setActivePinia(createPinia())
    const open = vi.fn()
    await block(open, call).trigger("click")
    expect(open.mock.calls).toEqual([[""]])
    await block(open, { ...call, args: { place: "android" } }).trigger("click")
    await block(open, { ...call, name: "browser_act" }).trigger("click")
    expect(open.mock.calls.slice(1)).toEqual([["android"], ["browser"]])
    expect(block(null, call).exists()).toBe(false)
    expect(block(open, { ...call, name: "read" }).exists()).toBe(false)
  })
})
