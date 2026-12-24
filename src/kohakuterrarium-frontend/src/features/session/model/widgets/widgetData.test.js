import { describe, expect, it } from "vitest"

import { artifactFileName, artifactViewer, channelRows, focusedCreature } from "./widgetData"

const instance = {
  creatures: [
    { name: "planner", listen_channels: ["tasks"], send_channels: ["plan", "planner"] },
    { name: "critic", listen_channels: ["plan"], send_channels: ["tasks"], llm_name: "gpt" },
  ],
  channels: [{ name: "tasks" }, { name: "plan" }, { name: "planner" }],
}

describe("focusedCreature", () => {
  it("follows the open creature conversation, not a channel", () => {
    expect(focusedCreature(instance, "critic")).toBe("critic")
    expect(focusedCreature(instance, "ch:tasks")).toBe(null)
  })

  it("falls back to a solo session's only creature", () => {
    expect(focusedCreature({ creatures: [{ name: "solo" }] }, "ch:x")).toBe("solo")
    expect(focusedCreature({ creatures: [] }, "root")).toBe(null)
  })
})

describe("channelRows", () => {
  it("counts members once across listen and send, hides aliases, carries unread", () => {
    const rows = channelRows(instance, { "ch:tasks": 3 })
    expect(rows.map((r) => [r.name, r.members, r.unread])).toEqual([
      ["tasks", 2, 3],
      ["plan", 2, 0],
    ])
    expect(rows[0].listeners).toEqual(["planner"])
    expect(rows[0].senders).toEqual(["critic"])
  })
})

describe("artifacts", () => {
  it("names downloads by type and picks a viewer", () => {
    expect(artifactFileName({ name: "my plot!", type: "image", lang: "webp" })).toBe(
      "my_plot_.webp",
    )
    expect(artifactFileName({ name: "a", type: "code", lang: "py" })).toBe("a.py")
    expect(artifactViewer({ type: "svg" })).toBe("code")
    expect(artifactViewer({ type: "markdown" })).toBe("markdown")
    expect(artifactViewer({ type: "widget" })).toBe("widget")
  })
})
