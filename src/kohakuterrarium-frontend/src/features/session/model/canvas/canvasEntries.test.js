import { describe, expect, it } from "vitest"

import { canvasEntries } from "./canvasEntries.js"

const pearl = (id, at) => ({
  key: `pearl:a:${id}`,
  pearl_id: id,
  title: id,
  kind: "page",
  versions: [],
  latest: { made_at: at },
})
const local = (sourceId, content, type = "code") => ({ sourceId, content, type, name: sourceId })

describe("canvasEntries", () => {
  const locals = [
    local("pin:1", "print(1)"),
    local("widget:w1", "w1", "widget"),
    local("widget:w9", "w9", "widget"),
    local("widget:ui", "ui", "widget"),
    local("file:chart", "/api/sessions/s/artifacts/a.png", "image"),
    local("file:outside", "/api/files/raw?path=b.png", "image"),
  ]
  const messages = {
    w9: { renderer: "kt.app", spec: { document_url: "/api/sessions/s/artifacts/x" } },
    ui: { renderer: "kt.ui", spec: {} },
  }
  const widget = (id) => messages[id] || null
  it("lists what is being written first, named after the pearl it changes", () => {
    const draft = (more) => ({ pearl: "", kind: "", title: "", text: "x", ...more })
    const old = { ...pearl("w1", 5), creature: "a", kind: "doc", title: "Plan" }
    const entries = canvasEntries({
      drafts: [
        { creature: "a", draft: draft({ pearl: "w1" }) },
        { creature: "b", draft: draft({ kind: "page" }) },
        { creature: "c", draft: draft({ kind: "code", title: "a.py" }) },
      ],
      pearls: [old],
      untitled: "Untitled",
    })
    expect(entries.map((one) => [one.key, one.name, one.draft?.kind])).toEqual([
      ["draft:a", "Plan", "doc"],
      ["draft:b", "Untitled", "page"],
      ["draft:c", "a.py", "code"],
      ["pearl:a:w1", "Plan", undefined],
    ])
  })

  const keys = (options) => canvasEntries(options).map((entry) => entry.key)

  it("lists pearls newest first, then only what has no record", () => {
    const pearls = [pearl("w1", 1), pearl("w2", 5)]
    expect(keys({ pearls, locals, recorded: true, widget })).toEqual([
      "pearl:a:w2",
      "pearl:a:w1",
      "local:file:outside",
      "local:widget:ui",
      "local:pin:1",
    ])
  })

  it("shows a generated picture once, as the pearl that holds it", () => {
    const artifact = "generated_images/ab/a red fox.png"
    const url = "/api/sessions/s/artifacts/generated_images/ab/a%20red%20fox.png"
    const fox = { ...pearl("i1", 1), kind: "image", versions: [{ artifact }] }
    const pictures = [local("m1:image:0", url, "image"), local("m2:image:0", "data:x", "image")]
    expect(keys({ pearls: [fox], locals: pictures, recorded: true })).toEqual([
      "pearl:a:i1",
      "local:m2:image:0",
    ])
  })

  it("does not bring back what the user deleted, though the conversation still holds it", () => {
    const deleted = { ids: new Set(["w9"]), artifacts: ["generated_images/a b.png"] }
    const url = "/api/sessions/s/artifacts/generated_images/a%20b.png"
    const held = [local("m1:image:0", url, "image"), local("widget:w9", "w9", "widget")]
    // An older session recorded no document of its page.
    const old = () => ({ renderer: "kt.app", spec: {} })
    expect(keys({ deleted, locals: held, recorded: true, widget: old })).toEqual([])
    expect(keys({ locals: held, recorded: true, widget: old })).toHaveLength(2)
  })

  it("keeps everything the conversation holds when the creature has no session", () => {
    expect(keys({ locals, recorded: false, widget })).toHaveLength(locals.length)
  })
})
