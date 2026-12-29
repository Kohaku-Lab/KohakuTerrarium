// @vitest-environment node
import { readFileSync, readdirSync } from "node:fs"

import { describe, expect, it } from "vitest"

import { LANGUAGES } from "@/platform/i18n/languages.js"
import { OF_DRIVES, SENTENCES, expressionOf, saidError } from "./saidErrors"

const PYTHON = "../kohakuterrarium/"
/** Sentences that are put together from parts: what stands in the source for each. */
const PUT_TOGETHER = {
  "{what} is not in the file": "{name} is not in {of}",
  "Nothing was changed.\n": '["Nothing was changed.", *',
  "You have {count} of {most} creatures below you": "{has} {used} of {limit} creatures below",
}
const AXES = ["network", "fs_read", "fs_write", "syscall", "tool"]

/** The Python of the tools with every text in one piece, however its lines are broken. */
function sources() {
  return readdirSync(PYTHON, { recursive: true })
    .filter((file) => file.endsWith(".py"))
    .map((file) => readFileSync(PYTHON + file, "utf8").replace(/(["'])\s*\n\s*f?\1/g, ""))
    .join("\n")
    .replace(/\{([^{}\n]+)!r\}/g, "'{$1}'")
    .replaceAll("\\\\n", "\n")
    .replaceAll("\\n", "\n")
}

describe("KT's own words for a failed call", () => {
  it("are looked for as the tools write them now", () => {
    const written = sources()
    const gone = [...SENTENCES, ...OF_DRIVES]
      .map(([, sentence]) => sentence)
      .filter((sentence) => {
        if (PUT_TOGETHER[sentence]) return !written.includes(PUT_TOGETHER[sentence])
        const slot = () => "(?:\\{[^{}\\n]+\\}\\w*|[\\w.-]+)"
        return !new RegExp(expressionOf(sentence, slot)).test(written)
      })
    expect(gone).toEqual([])
  }, 30_000)

  it("have a text in every language that takes the values found", () => {
    const keys = [...SENTENCES, ...OF_DRIVES].flatMap(([key]) =>
      key.includes("{axis}") ? AXES.map((axis) => key.replace("{axis}", axis)) : [key],
    )
    for (const language of LANGUAGES) {
      const said = JSON.parse(readFileSync(`${PYTHON}builtins/tool_words/${language}.json`, "utf8"))
      for (const key of keys) expect(said[`chat.said.${key}`], `${language} ${key}`).toBeTruthy()
    }
  })

  it.each([
    [
      "ERROR: Command execution timed out after 5s. The computer slept meanwhile.",
      "timedOut",
      { time: "5s" },
    ],
    [
      "ERROR: File not found: C:\\w\\a b.py. Files of that name: x/a b.py",
      "pathMissing",
      { path: "C:\\w\\a b.py" },
    ],
    [
      "Error: File not found: notes/a.txt (working folder: /w)",
      "pathMissing",
      { path: "notes/a.txt" },
    ],
    ["ERROR: No path provided", "missing", { name: "path" }],
    ["ERROR: 'old' and 'new' are required", "missing", { name: "old, new" }],
    ["ERROR: old is in the file 3 times\nmore", "textTwice", { count: "3" }],
    ["ERROR: Unknown shell type: fish. Available: bash", "noShell", { name: "fish" }],
    [
      "ERROR: C:\\w\\a. b.py cannot be reached, because D:\\ is not there.",
      "computer.no_drive",
      { path: "C:\\w\\a. b.py", drive: "D:\\" },
    ],
    ["ERROR: SandboxViolation[fs_write]: path is denied", "sandbox.fs_write", {}],
  ])("%s", (result, key, values) => {
    const said = saidError(result)
    expect(said.key).toBe(`chat.said.${key}`)
    expect(said.values).toMatchObject(values)
  })

  it("leave the words of a program or a service alone", () => {
    for (const result of [
      "ERROR: Command exited with code 1\nFile not found: a.txt",
      "ERROR: conflict: main and topic both changed a.py",
      "ERROR: the server said: url is required",
      null,
    ])
      expect(saidError(result, "bash")).toBe(null)
    expect(saidError("conflict: changed", "drive_update").key).toBe("chat.said.driveChanged")
  })
})
