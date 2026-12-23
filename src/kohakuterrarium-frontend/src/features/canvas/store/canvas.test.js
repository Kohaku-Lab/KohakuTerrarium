import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { createPinia, setActivePinia } from "pinia"

import { MAX_CANVAS_ARTIFACTS, useCanvasStore } from "./canvas.js"

beforeEach(() => {
  localStorage.clear()
  setActivePinia(createPinia())
})

afterEach(() => vi.restoreAllMocks())

describe("canvas store — artifact detection", () => {
  it("picks up explicit ##canvas## markers with name + lang", () => {
    const store = useCanvasStore()
    const msg = {
      id: "m1",
      role: "assistant",
      parts: [
        {
          type: "text",
          content:
            "Here is the file:\n##canvas name=hello lang=py##\nprint('hi')\n##canvas##\nDone.",
        },
      ],
    }
    store.scanMessage(msg)
    expect(store.artifacts).toHaveLength(1)
    const a = store.artifacts[0]
    expect(a.type).toBe("code")
    expect(a.lang).toBe("py")
    expect(a.content).toContain("print('hi')")
  })

  it("never turns a long fenced code block into an artifact by itself", () => {
    const store = useCanvasStore()
    const body = Array.from({ length: 40 }, (_, i) => `line ${i}`).join("\n")
    const msg = {
      id: "m2",
      role: "assistant",
      parts: [{ type: "text", content: "See below:\n```python\n" + body + "\n```\n" }],
    }
    store.scanMessage(msg)
    expect(store.artifacts).toHaveLength(0)
  })
  it("ignores short fenced code blocks", () => {
    const store = useCanvasStore()
    const msg = {
      id: "m3",
      role: "assistant",
      parts: [{ type: "text", content: "Here:\n```js\nlet x = 1;\n```" }],
    }
    store.scanMessage(msg)
    expect(store.artifacts).toHaveLength(0)
  })

  it("updates content on re-scan with changed content", () => {
    const store = useCanvasStore()
    const art = store.upsertArtifact({ sourceId: "abc", content: "v1 body", lang: "js" })
    store.upsertArtifact({ sourceId: "abc", content: "v2 body", lang: "js" })
    expect(store.artifacts).toHaveLength(1)
    expect(store.artifacts[0].id).toBe(art.id)
    expect(store.artifacts[0].content).toBe("v2 body")
    expect(store.artifacts[0].name).toBe("v2 body")
    expect(store.activeId).toBe(art.id)
  })

  it("does not steal selection when an older artifact's content refreshes", () => {
    const store = useCanvasStore()
    const first = store.upsertArtifact({ sourceId: "old", content: "file://a.png", type: "image" })
    const second = store.upsertArtifact({ sourceId: "new", content: "file://b.png", type: "image" })
    expect(store.activeId).toBe(second.id)
    store.upsertArtifact({ sourceId: "old", content: "/api/files/raw?path=a.png", type: "image" })
    expect(store.activeId).toBe(second.id)
    expect(first.content).toBe("/api/files/raw?path=a.png")
  })

  it("a new publish becomes active even after the user clicked an older tab", () => {
    const store = useCanvasStore()
    const first = store.upsertArtifact({ sourceId: "a", content: "one", lang: "js" })
    store.upsertArtifact({ sourceId: "b", content: "two", lang: "js" })
    store.setActive(first.id)
    const third = store.upsertArtifact({ sourceId: "c", content: "three", lang: "js" })
    expect(store.activeId).toBe(third.id)
    expect(store.artifacts).toHaveLength(3)
  })

  it("auto-activates newly detected artifacts after an activation catch-up scan", () => {
    const store = useCanvasStore()
    const oldMsg = {
      id: "old",
      role: "assistant",
      parts: [{ type: "text", content: "##canvas name=old lang=py##\nprint('old')\n##canvas##" }],
    }
    const newMsg = {
      id: "new",
      role: "assistant",
      parts: [{ type: "text", content: "##canvas name=new lang=py##\nprint('new')\n##canvas##" }],
    }

    store.scanMessage(oldMsg)
    const oldActive = store.activeId
    store.scanMessage(newMsg)

    expect(store.artifacts).toHaveLength(2)
    expect(store.activeId).not.toBe(oldActive)
    expect(store.activeArtifact.content).toContain("print('new')")
  })

  it("skips upsert when content is identical", () => {
    const store = useCanvasStore()
    store.upsertArtifact({ sourceId: "abc", content: "same", lang: "js" })
    store.upsertArtifact({ sourceId: "abc", content: "same", lang: "js" })
    expect(store.artifacts).toHaveLength(1)
  })

  it("picks up assistant image_url parts as image artifacts", () => {
    const store = useCanvasStore()
    const msg = {
      id: "m4",
      role: "assistant",
      parts: [
        { type: "text", content: "Here you go:" },
        {
          type: "image_url",
          image_url: { url: "data:image/png;base64,iVBORw0KGgo=", detail: "auto" },
          meta: { revised_prompt: "A cat", output_format: "png" },
        },
      ],
    }
    store.scanMessage(msg)
    expect(store.artifacts).toHaveLength(1)
    const a = store.artifacts[0]
    expect(a.type).toBe("image")
    expect(a.lang).toBe("png")
    expect(a.name).toContain("A cat")
    expect(a.content).toMatch(/^data:image\/png;base64,/)
  })

  it("keeps one artifact per image when history reload re-keys the message", () => {
    const store = useCanvasStore()
    const body = Array.from({ length: 20 }, (_, i) => `line ${i}`).join("\n")
    const parts = [
      { type: "text", content: "Code:\n```python\n" + body + "\n```\n" },
      { type: "image_url", image_url: { url: "data:image/png;base64,QUJD" }, meta: {} },
    ]
    store.scanMessages([{ id: "m_1712345", role: "assistant", parts }])
    expect(store.artifacts).toHaveLength(1)
    const reloaded = parts.map((p) => ({ ...p }))
    store.scanMessages([{ id: "h_evt_42", role: "assistant", parts: reloaded }])
    expect(store.artifacts.map((a) => a.type)).toEqual(["image"])
  })
  it("keeps a closed image closed after history reload re-keys its message", () => {
    const store = useCanvasStore()
    const image = { type: "image_url", image_url: { url: "data:image/png;base64,REVG" } }
    store.scanMessages([{ id: "m_1", role: "assistant", parts: [image] }])
    store.dismissArtifact(store.artifacts[0].id)
    store.scanMessages([{ id: "h_7", role: "assistant", parts: [{ ...image }] }])
    expect(store.artifacts).toHaveLength(0)
  })

  it("shows a new message's block even when an older, still-present message's identical block was closed", () => {
    const store = useCanvasStore()
    const image = { type: "image_url", image_url: { url: "data:image/png;base64,SAME" } }
    const first = { id: "m_1", role: "assistant", parts: [image] }
    store.scanMessages([first])
    store.dismissArtifact(store.artifacts[0].id)
    store.scanMessages([first, { id: "m_2", role: "assistant", parts: [{ ...image }] }])
    expect(store.artifacts.map((a) => a.sourceId)).toEqual(["m_2:image:0"])
  })

  it("keeps one artifact, owned by the first message, for identical blocks in two live messages", () => {
    const store = useCanvasStore()
    const image = { type: "image_url", image_url: { url: "data:image/png;base64,TWIN" } }
    const messages = [
      { id: "m_1", role: "assistant", parts: [image] },
      { id: "m_2", role: "assistant", parts: [{ ...image }] },
    ]
    store.scanMessages(messages)
    store.scanMessages(messages)
    expect(store.artifacts.map((a) => a.sourceId)).toEqual(["m_1:image:0"])
  })

  it("moves a closed block's persisted dismissal to its re-keyed message and drops the old key", () => {
    const image = { type: "image_url", image_url: { url: "data:image/png;base64,PERSIST" } }
    let store = useCanvasStore("rekey-dismissal")
    store.scanMessages([{ id: "m_1", role: "assistant", parts: [image] }])
    store.dismissArtifact(store.artifacts[0].id)
    store.scanMessages([{ id: "h_9", role: "assistant", parts: [{ ...image }] }])
    const saved = JSON.parse(localStorage.getItem("kt-canvas-dismissals:rekey-dismissal"))
    expect(saved.map(([source]) => source)).toEqual(["h_9:image:0"])
    setActivePinia(createPinia())
    store = useCanvasStore("rekey-dismissal")
    store.scanMessages([{ id: "h_9", role: "assistant", parts: [{ ...image }] }])
    expect(store.artifacts).toHaveLength(0)
  })

  it("infers image format from a data URL when meta is missing", () => {
    const store = useCanvasStore()
    const msg = {
      id: "m5",
      role: "assistant",
      parts: [
        {
          type: "image_url",
          image_url: { url: "data:image/webp;base64,Rg==" },
        },
      ],
    }
    store.scanMessage(msg)
    expect(store.artifacts).toHaveLength(1)
    expect(store.artifacts[0].lang).toBe("webp")
  })

  it("skips non-assistant messages", () => {
    const store = useCanvasStore()
    const bigBody = Array.from({ length: 20 }).fill("x").join("\n")
    store.scanMessage({
      id: "u1",
      role: "user",
      content: "```py\n" + bigBody + "\n```",
    })
    expect(store.artifacts).toHaveLength(0)
  })

  it("isolates artifacts by Pinia scope (one canvas instance per attach)", () => {
    // Pre-refactor the singleton canvas store kept ``byScope`` maps
    // internally; now each Pinia scope gets its own canvas instance.
    // Two scopes scanning the SAME message produce independent
    // artifact lists.
    const root = useCanvasStore("i1::root")
    const worker = useCanvasStore("i1::worker")
    const msg = {
      id: "m6",
      role: "assistant",
      parts: [{ type: "text", content: "##canvas name=one lang=py##\nprint('a')\n##canvas##" }],
    }

    root.scanMessage(msg)
    expect(root.artifacts).toHaveLength(1)
    expect(worker.artifacts).toHaveLength(0)

    worker.scanMessage(msg)
    expect(worker.artifacts).toHaveLength(1)
    expect(root.artifacts).toHaveLength(1)

    // Mutating one scope leaves the other untouched.
    root.dismiss()
    expect(root.dismissed).toBe(true)
    expect(worker.dismissed).toBe(false)
  })
})

describe("canvas store — what the user pins", () => {
  it("names the last pin, and brings back one that was closed", () => {
    const store = useCanvasStore()
    const first = store.pinBlock({ content: "print(1)", lang: "py" })
    expect(store.lastPinned).toEqual({ sourceId: first.sourceId })
    store.dismissArtifact(first.id)
    expect(store.artifacts).toHaveLength(0)

    const before = store.lastPinned
    const again = store.pinBlock({ content: "print(1)", lang: "py" })
    expect(again.sourceId).toBe(first.sourceId)
    expect(store.artifacts).toHaveLength(1)
    expect(store.lastPinned).not.toBe(before)
  })
})

describe("canvas store — write / edit canvas_preview (Feat 1)", () => {
  it("leaves write / edit text previews in their tool block", () => {
    const store = useCanvasStore()
    for (const name of ["write", "edit", "multi_edit"]) {
      store.scanMessage({
        id: `m_${name}`,
        role: "assistant",
        parts: [
          {
            type: "tool",
            name,
            status: "done",
            resultMeta: {
              canvas_preview: {
                kind: name,
                file_path: "src/a.py",
                lang: "python",
                content: "x = 1",
              },
            },
          },
        ],
      })
    }
    expect(store.artifacts).toHaveLength(0)
  })
  it("re-publishing the same image path updates the existing artifact in place", () => {
    const store = useCanvasStore()
    const publish = (jobId, url) => ({
      id: `m_${jobId}`,
      role: "assistant",
      parts: [
        {
          type: "tool",
          name: "canvas_image",
          status: "done",
          jobId,
          resultMeta: {
            canvas_preview: { kind: "image", file_path: "out.png", lang: "png", content: url },
          },
        },
      ],
    })
    store.scanMessage(publish("j1", "/api/sessions/s/artifacts/a.png"))
    store.scanMessage(publish("j2", "/api/sessions/s/artifacts/b.png"))
    expect(store.artifacts).toHaveLength(1)
    expect(store.artifacts[0].content).toBe("/api/sessions/s/artifacts/b.png")
  })
  it("skips tool parts whose preview is truncated (content === null)", () => {
    // Files over PREVIEW_MAX_BYTES surface ``content: null, truncated:
    // true``. Showing an empty code bubble would be misleading —
    // better to skip and let the FE offer a "fetch full content" stub.
    const store = useCanvasStore()
    const msg = {
      id: "m_huge",
      role: "assistant",
      parts: [
        {
          type: "tool",
          name: "write",
          resultMeta: {
            canvas_preview: {
              kind: "write",
              file_path: "/repo/huge.bin",
              lang: "text",
              content: null,
              bytes: 999999,
              truncated: true,
            },
          },
        },
      ],
    }
    store.scanMessage(msg)
    expect(store.artifacts).toHaveLength(0)
  })

  it("tool parts without canvas_preview are ignored", () => {
    // Regression: non-file tools (bash, glob, etc.) must NOT spawn
    // canvas artifacts. The detector only fires when the tool result
    // carries a ``canvas_preview`` dict.
    const store = useCanvasStore()
    const msg = {
      id: "m_bash",
      role: "assistant",
      parts: [{ type: "tool", name: "bash", resultMeta: { other: "data" }, result: "ok" }],
    }
    store.scanMessage(msg)
    expect(store.artifacts).toHaveLength(0)
  })
})

describe("canvas store — canvas_image preview", () => {
  it("refreshes the live file fallback when the same image path is published again", () => {
    const store = useCanvasStore()
    const publish = (jobId) =>
      store.scanMessage({
        id: "same-message",
        role: "assistant",
        parts: [
          {
            type: "tool",
            jobId,
            resultMeta: {
              canvas_preview: {
                kind: "image",
                file_path: "/work/out.png",
                lang: "png",
                content: "file:///work/out.png",
              },
            },
          },
        ],
      })
    publish("first")
    const firstId = store.activeId
    const firstUrl = store.activeArtifact.content
    publish("second")
    expect(store.activeId).toBe(firstId)
    expect(store.artifacts).toHaveLength(1)
    expect(store.activeArtifact.content).not.toBe(firstUrl)
    expect(store.activeArtifact.content).toContain("path=%2Fwork%2Fout.png")
    const secondUrl = store.activeArtifact.content
    publish("second")
    expect(store.activeArtifact.content).toBe(secondUrl)
  })

  it("picks up kind image as an image artifact, not code", () => {
    const store = useCanvasStore()
    const msg = {
      id: "m_img",
      role: "assistant",
      parts: [
        {
          type: "tool",
          name: "canvas_image",
          status: "done",
          resultMeta: {
            canvas_preview: {
              kind: "image",
              file_path: "/Users/me/out.png",
              lang: "png",
              content: "file:///Users/me/out.png",
              bytes: 1200,
              truncated: false,
            },
          },
        },
      ],
    }
    store.scanMessage(msg)
    expect(store.artifacts).toHaveLength(1)
    const a = store.artifacts[0]
    expect(a.type).toBe("image")
    expect(a.lang).toBe("png")
    expect(a.sourceId).toBe("file:/Users/me/out.png")
    expect(a.content).toBe(
      `/api/files/raw?path=${encodeURIComponent("/Users/me/out.png")}&canvas_revision=m_img%3Atool%3A0`,
    )
  })

  it("keeps a session artifact URL as the image content", () => {
    const store = useCanvasStore()
    const url = "/api/sessions/abc/artifacts/canvas_images/shot.png"
    const msg = {
      id: "m_art",
      role: "assistant",
      parts: [
        {
          type: "tool",
          name: "canvas_image",
          resultMeta: {
            canvas_preview: {
              kind: "image",
              file_path: "/work/shot.png",
              lang: "png",
              content: url,
              bytes: 80,
              truncated: false,
            },
          },
        },
      ],
    }
    store.scanMessage(msg)
    expect(store.artifacts[0].type).toBe("image")
    expect(store.artifacts[0].content).toBe(url)
  })

  it("re-promoting the same path updates the existing image", () => {
    const store = useCanvasStore()
    const make = (id, content) => ({
      id,
      role: "assistant",
      parts: [
        {
          type: "tool",
          name: "canvas_image",
          resultMeta: {
            canvas_preview: {
              kind: "image",
              file_path: "/work/out.png",
              lang: "png",
              content,
              bytes: 10,
              truncated: false,
            },
          },
        },
      ],
    })
    store.scanMessage(make("m1", "/api/sessions/s/artifacts/canvas_images/a.png"))
    store.scanMessage(make("m2", "/api/sessions/s/artifacts/canvas_images/b.png"))
    expect(store.artifacts).toHaveLength(1)
    expect(store.artifacts[0].content).toBe("/api/sessions/s/artifacts/canvas_images/b.png")
    expect(store.activeArtifact?.content).toBe("/api/sessions/s/artifacts/canvas_images/b.png")
  })
})

describe("canvas store — dismiss and cap", () => {
  it("keeps closed publications hidden after reload and isolates session scopes", () => {
    const publish = (store, revisionId, content = "/api/sessions/s/artifacts/grid.png") =>
      store.upsertArtifact({ sourceId: "file:/work/grid.png", revisionId, content, type: "image" })
    let store = useCanvasStore("persisted-session")
    publish(store, "call-1", "/api/sessions/s/artifacts/old.png")
    const latest = publish(store, "call-2")
    store.dismissArtifact(latest.id)

    setActivePinia(createPinia())
    store = useCanvasStore("persisted-session")
    publish(store, "call-1", "/api/sessions/s/artifacts/old.png")
    publish(store, "call-2")
    expect(store.artifacts).toHaveLength(0)
    publish(useCanvasStore("another-session"), "call-2")
    expect(useCanvasStore("another-session").artifacts).toHaveLength(1)

    publish(store, "call-3")
    expect(store.activeArtifact.content).toBe("/api/sessions/s/artifacts/grid.png")
    store.clearArtifacts()
    setActivePinia(createPinia())
    store = useCanvasStore("persisted-session")
    publish(store, "call-3")
    expect(store.artifacts).toHaveLength(0)
    store.reset()
    setActivePinia(createPinia())
    store = useCanvasStore("persisted-session")
    publish(store, "call-3")
    expect(store.artifacts).toHaveLength(1)
  })

  it("persists dismissals without copying image data or document bodies", () => {
    const store = useCanvasStore("compact-dismissals")
    const content = "data:image/png;base64," + "ABCD".repeat(300000)
    const artifact = store.upsertArtifact({ sourceId: "image", content, type: "image" })
    store.dismissArtifact(artifact.id)
    const saved = Object.keys(localStorage)
      .map((key) => localStorage.getItem(key))
      .join("")
    expect(saved.length).toBeGreaterThan(0)
    expect(saved.length).toBeLessThan(1000)
    expect(saved).not.toContain("data:image")
    setActivePinia(createPinia())
    const restored = useCanvasStore("compact-dismissals")
    restored.upsertArtifact({ sourceId: "image", content, type: "image" })
    expect(restored.artifacts).toHaveLength(0)
    restored.upsertArtifact({
      sourceId: "image",
      content: content.slice(0, -1) + "Z",
      type: "image",
    })
    expect(restored.artifacts).toHaveLength(1)
  })

  it("keeps both path aliases hidden when each alias has a dismissed publication", () => {
    let store = useCanvasStore("two-dismissed-aliases")
    const first = store.upsertArtifact({
      sourceId: "file:grid.png",
      revisionId: "call1",
      content: "first.png",
      type: "image",
    })
    store.dismissArtifact(first.id)
    const second = store.upsertArtifact({
      sourceId: "file:/work/grid.png",
      revisionId: "call2",
      content: "second.png",
      type: "image",
    })
    store.dismissArtifact(second.id)
    setActivePinia(createPinia())
    store = useCanvasStore("two-dismissed-aliases")
    store.upsertArtifact({
      sourceId: "file:grid.png",
      revisionId: "call2",
      content: "second.png",
      type: "image",
    })
    expect(store.artifacts).toHaveLength(0)
  })

  it.each(["broken JSON", "{}", '[null, [42, []], ["bad", false]]'])(
    "ignores corrupt dismissal data: %s",
    (saved) => {
      localStorage.setItem("kt-canvas-dismissals:corrupt", saved)
      const store = useCanvasStore("corrupt")
      store.upsertArtifact({ sourceId: "a", content: "hello" })
      expect(store.artifacts).toHaveLength(1)
    },
  )

  it("keeps in-memory dismissals when browser storage is blocked", () => {
    for (const name of ["getItem", "setItem", "removeItem"]) {
      vi.spyOn(Storage.prototype, name).mockImplementation(() => {
        throw new Error("storage blocked")
      })
    }
    const store = useCanvasStore("blocked-storage")
    const artifact = store.upsertArtifact({ sourceId: "a", content: "hello" })
    store.dismissArtifact(artifact.id)
    store.upsertArtifact({ sourceId: "a", content: "hello" })
    expect(store.artifacts).toHaveLength(0)
  })

  it("a new publication can restore previously seen content", () => {
    const store = useCanvasStore()
    const publish = (revisionId, content) =>
      store.upsertArtifact({
        sourceId: "file:/work/out.png",
        revisionId,
        content,
        type: "image",
      })
    publish("call1", "a.png")
    const latest = publish("call2", "b.png")
    store.dismissArtifact(latest.id)
    publish("call1", "a.png")
    publish("call2", "b.png")
    expect(store.artifacts).toHaveLength(0)
    publish("call3", "a.png")
    expect(store.activeArtifact.content).toBe("a.png")
  })

  it("dismissArtifact removes a tile and a later upsert of that source stays gone", () => {
    const store = useCanvasStore()
    const first = store.upsertArtifact({ sourceId: "keep", content: "a", lang: "js" })
    const gone = store.upsertArtifact({ sourceId: "drop", content: "b", lang: "js" })
    store.dismissArtifact(gone.id)
    expect(store.artifacts.map((a) => a.sourceId)).toEqual(["keep"])
    expect(store.activeId).toBe(first.id)
    store.upsertArtifact({ sourceId: "drop", content: "b", lang: "js" })
    expect(store.artifacts.map((a) => a.sourceId)).toEqual(["keep"])
  })

  it("an edit of a dismissed path puts the tile back and selects it", () => {
    const store = useCanvasStore()
    const gone = store.upsertArtifact({ sourceId: "file:/work/a.py", content: "v1", lang: "py" })
    store.dismissArtifact(gone.id)
    store.upsertArtifact({ sourceId: "file:/work/a.py", content: "v1", lang: "py" })
    expect(store.artifacts).toHaveLength(0)
    const back = store.upsertArtifact({ sourceId: "file:/work/a.py", content: "v2", lang: "py" })
    expect(store.artifacts).toHaveLength(1)
    expect(store.artifacts[0].content).toBe("v2")
    expect(store.activeId).toBe(back.id)
  })

  it("rescan of an older version does not reopen a dismissed path", () => {
    const store = useCanvasStore()
    store.upsertArtifact({ sourceId: "file:/work/a.py", content: "v1", lang: "py" })
    const latest = store.upsertArtifact({ sourceId: "file:/work/a.py", content: "v2", lang: "py" })
    store.dismissArtifact(latest.id)
    store.upsertArtifact({ sourceId: "file:/work/a.py", content: "v1", lang: "py" })
    store.upsertArtifact({ sourceId: "file:/work/a.py", content: "v2", lang: "py" })
    expect(store.artifacts).toHaveLength(0)
  })

  it("scanMessage does not restore a dismissed file preview", () => {
    const store = useCanvasStore()
    const msg = {
      id: "m_drop",
      role: "assistant",
      parts: [
        {
          type: "tool",
          name: "canvas_image",
          resultMeta: {
            canvas_preview: {
              kind: "image",
              file_path: "/work/gone.png",
              lang: "png",
              content: "/api/files/raw?path=gone.png",
              bytes: 10,
              truncated: false,
            },
          },
        },
      ],
    }
    store.scanMessage(msg)
    expect(store.artifacts).toHaveLength(1)
    store.dismissArtifact(store.artifacts[0].id)
    store.scanMessage(msg)
    expect(store.artifacts).toHaveLength(0)
  })

  it("clearArtifacts hides every current tile from later scans", () => {
    const store = useCanvasStore()
    store.upsertArtifact({ sourceId: "a", content: "1", lang: "js" })
    store.upsertArtifact({ sourceId: "b", content: "2", lang: "js" })
    store.clearArtifacts()
    expect(store.artifacts).toHaveLength(0)
    expect(store.activeId).toBeNull()
    store.upsertArtifact({ sourceId: "a", content: "1", lang: "js" })
    expect(store.artifacts).toHaveLength(0)
    const back = store.upsertArtifact({ sourceId: "a", content: "1-edited", lang: "js" })
    expect(store.artifacts.map((a) => a.sourceId)).toEqual(["a"])
    expect(store.activeId).toBe(back.id)
  })

  it("evicts the oldest tile once the cap is exceeded", () => {
    const store = useCanvasStore()
    for (let i = 0; i < MAX_CANVAS_ARTIFACTS + 1; i++) {
      store.upsertArtifact({ sourceId: `n${i}`, content: String(i), lang: "js" })
    }
    expect(store.artifacts).toHaveLength(MAX_CANVAS_ARTIFACTS)
    expect(store.artifacts[0].sourceId).toBe("n1")
    expect(store.artifacts.at(-1).sourceId).toBe(`n${MAX_CANVAS_ARTIFACTS}`)
    store.upsertArtifact({ sourceId: "n0", content: "0", lang: "js" })
    expect(store.artifacts.some((a) => a.sourceId === "n0")).toBe(false)
    store.upsertArtifact({ sourceId: "n0", content: "again", lang: "js" })
    expect(store.artifacts.at(-1).sourceId).toBe("n0")
    expect(store.artifacts).toHaveLength(MAX_CANVAS_ARTIFACTS)
    expect(store.artifacts.some((a) => a.sourceId === "n1")).toBe(false)
  })

  it("scanMessage reopens a dismissed image after a later publication", () => {
    const store = useCanvasStore()
    const publish = (jobId, url) => ({
      id: `m_${jobId}`,
      role: "assistant",
      parts: [
        {
          type: "tool",
          name: "canvas_image",
          status: "done",
          jobId,
          resultMeta: {
            canvas_preview: { kind: "image", file_path: "out.png", lang: "png", content: url },
          },
        },
      ],
    })
    store.scanMessage(publish("j1", "/api/sessions/s/artifacts/a.png"))
    store.dismissArtifact(store.artifacts[0].id)
    store.scanMessage(publish("j1", "/api/sessions/s/artifacts/a.png"))
    expect(store.artifacts).toHaveLength(0)
    store.scanMessage(publish("j2", "/api/sessions/s/artifacts/b.png"))
    expect(store.artifacts.map((a) => a.content)).toEqual(["/api/sessions/s/artifacts/b.png"])
  })
})

describe("canvas store — historical canvas_image recovery", () => {
  const url = "/api/sessions/s/artifacts/canvas_images/digest/grid.png"
  const message = (name = "canvas_image", status = "done") => ({
    id: "reply",
    role: "assistant",
    parts: [
      {
        type: "tool",
        name,
        status,
        jobId: "canvas_image_call1",
        args: { path: "/work/grid.png" },
        resultParts: [{ type: "image_url", image_url: { url }, meta: { source_name: "grid.png" } }],
      },
    ],
  })

  it("recovers a completed canvas_image without preview metadata from its image result", () => {
    const store = useCanvasStore()
    const msg = message()
    store.scanMessage(msg)
    expect(store.artifacts).toHaveLength(1)
    expect(store.activeArtifact).toMatchObject({
      sourceId: "file:/work/grid.png",
      content: url,
      type: "image",
    })
    msg.parts[0].resultMeta = {
      canvas_preview: { kind: "image", file_path: "/work/grid.png", content: url, lang: "png" },
    }
    store.scanMessage(msg)
    expect(store.artifacts).toHaveLength(1)
    store.dismissArtifact(store.activeId)
    delete msg.parts[0].resultMeta
    store.scanMessage(msg)
    expect(store.artifacts).toHaveLength(0)
  })

  it("reconciles relative and resolved paths for one publication across reloads", () => {
    let store = useCanvasStore("path-alias")
    const msg = message()
    msg.parts[0].args.path = "grid.png"
    store.scanMessage(msg)
    const id = store.activeId
    msg.parts[0].resultMeta = {
      canvas_preview: { kind: "image", file_path: "/work/grid.png", content: url, lang: "png" },
    }
    store.scanMessage(msg)
    expect(store.artifacts).toHaveLength(1)
    expect(store.activeId).toBe(id)
    store.dismissArtifact(id)
    setActivePinia(createPinia())
    store = useCanvasStore("path-alias")
    delete msg.parts[0].resultMeta
    store.scanMessage(msg)
    expect(store.artifacts).toHaveLength(0)
    msg.parts[0].jobId = "canvas_image_call2"
    store.scanMessage(msg)
    expect(store.artifacts).toHaveLength(1)
  })

  it("recovers the path from the canvas_image result when the call is outside the loaded page", () => {
    const store = useCanvasStore()
    const msg = message()
    delete msg.parts[0].args
    msg.parts[0].resultParts.unshift({ type: "text", text: "Canvas: /work/grid.png (40KB, png)" })
    store.scanMessage(msg)
    expect(store.activeArtifact.sourceId).toBe("file:/work/grid.png")
  })

  it.each([
    ["read", "done"],
    ["canvas_image", "error"],
    ["canvas_image", "running"],
  ])("does not promote %s results with status %s", (name, status) => {
    const store = useCanvasStore()
    store.scanMessage(message(name, status))
    expect(store.artifacts).toHaveLength(0)
  })
})

describe("canvas store — widgets and pins", () => {
  const widget = (extra = {}) => ({
    id: "ui_w1",
    role: "widget",
    eventId: "w_1",
    renderer: "kt.app",
    title: "Planner",
    surface: "canvas",
    ...extra,
  })

  it("a canvas-surface widget becomes one widget artifact named by its title", () => {
    const store = useCanvasStore()
    store.scanMessages([widget(), widget()])
    expect(store.artifacts).toHaveLength(1)
    const a = store.artifacts[0]
    expect([a.type, a.content, a.name, a.sourceId]).toEqual([
      "widget",
      "w_1",
      "Planner",
      "widget:w_1",
    ])
  })

  it("chat-surface widgets stay in the chat until the user pins them", () => {
    const store = useCanvasStore()
    const inChat = widget({ eventId: "w_2", surface: "chat" })
    store.scanMessages([inChat])
    expect(store.artifacts).toHaveLength(0)
    store.pinWidget(inChat)
    expect(store.widgetOnCanvas(inChat)).toBe(true)
    store.scanMessages([inChat])
    expect(store.artifacts.map((a) => a.sourceId)).toEqual(["widget:w_2"])
    expect(store.activeArtifact.content).toBe("w_2")
  })

  it("pinBlock adds a user-chosen code block once and selects it", () => {
    const store = useCanvasStore()
    const first = store.pinBlock({ content: "<b>hi</b>", lang: "HTML" })
    expect([first.type, first.lang]).toEqual(["html", "html"])
    expect(store.pinBlock({ content: "<b>hi</b>", lang: "html" }).id).toBe(first.id)
    expect(store.pinBlock({ content: "" })).toBeNull()
    expect(store.pinBlock({ content: "x = 1", lang: "python" }).type).toBe("code")
    expect(store.artifacts).toHaveLength(2)
  })
})
