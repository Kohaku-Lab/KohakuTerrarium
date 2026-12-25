import { describe, expect, it } from "vitest"

import { toolArgsProgressLabel } from "./toolArgsProgress.js"

const t = (key, params) => `${key}:${JSON.stringify(params)}`

describe("toolArgsProgressLabel", () => {
  it("names the canvas specially, other tools by name, and nothing without progress", () => {
    for (const name of ["canvas", "show_app"])
      expect(toolArgsProgressLabel({ name, chars: 2048 }, t)).toBe(
        'chat.writingCanvas:{"size":"2.0 KB"}',
      )
    expect(toolArgsProgressLabel({ name: "write", chars: 10 }, t)).toBe(
      'chat.writingTool:{"tool":"write","size":"10 B"}',
    )
    const file = "creatures\\tea/tools/brew.py"
    expect(toolArgsProgressLabel({ name: "write", chars: 10, file, lines: 40 }, t)).toBe(
      'chat.writingFileLine:{"file":"brew.py","n":40}',
    )
    expect(toolArgsProgressLabel({ name: "write", chars: 10, file, lines: 0 }, t)).toBe(
      'chat.writingFile:{"file":"brew.py"}',
    )
    expect(toolArgsProgressLabel(null, t)).toBeNull()
    expect(toolArgsProgressLabel({ name: "", chars: 1 }, t)).toBeNull()
  })
})
