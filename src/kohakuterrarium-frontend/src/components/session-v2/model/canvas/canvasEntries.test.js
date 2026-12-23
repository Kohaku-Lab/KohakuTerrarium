import { describe, expect, it } from "vitest"

import { canvasEntries } from "./canvasEntries.js"

const pearl = (id, at) => ({
  key: `pearl:a:${id}`,
  pearl_id: id,
  title: id,
  kind: "page",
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

  it("keeps everything the conversation holds when the creature has no session", () => {
    expect(keys({ locals, recorded: false, widget })).toHaveLength(locals.length)
  })
})
