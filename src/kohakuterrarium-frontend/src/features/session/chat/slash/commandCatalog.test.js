// @vitest-environment node
import { describe, expect, it } from "vitest"

import { arrangeCommands, pickOutcome } from "./commandCatalog"

const command = (name, extra = {}) => ({
  type: "command",
  name,
  aliases: [],
  source: "builtin",
  origin: null,
  ...extra,
})
const INVENTORY = {
  commands: [
    command("btw"),
    command("clear"),
    command("compact"),
    command("env"),
    command("goal", { source: "plugin", origin: "goal" }),
    command("model", { aliases: ["llm"] }),
    command("regen", { aliases: ["regenerate", "retry"] }),
    command("status", { aliases: ["info"] }),
    command("stop"),
    command("deploy", { source: "package", origin: "demo" }),
  ],
  skills: [{ type: "skill", name: "review" }],
}
const PAGES = ["status", "model", "env"]
const opens = (name) => PAGES.includes(name)
const shown = (needle, options = {}) =>
  arrangeCommands({ ...INVENTORY, needle }, { opens, ...options }).map(
    (entry) => `${entry.group}:${entry.name}`,
  )

describe("arrangeCommands", () => {
  it("lists every command and skill once, the starters on top", () => {
    expect(shown("")).toEqual([
      "used:goal",
      "used:btw",
      "used:model",
      "used:compact",
      "used:status",
      "talk:clear",
      "talk:regen",
      "session:stop",
      "setup:env",
      "more:deploy",
      "skills:review",
    ])
  })

  it("keeps the place and page of a command that got a new name", () => {
    const renamed = command("retry", { aliases: ["again", "regen"] })
    const [entry] = arrangeCommands(
      { commands: [renamed], skills: [] },
      { opens: (name) => name === "regen" },
    )
    expect(entry).toMatchObject({ group: "talk", opens: "regen", takes: "nothing" })
  })

  it("puts what the user uses most first, whatever it is", () => {
    const used = { "command:stop": 2, "skill:review": 7, "command:gone": 9 }
    expect(shown("", { used }).slice(0, 5)).toEqual([
      "used:review",
      "used:stop",
      "used:goal",
      "used:btw",
      "used:model",
    ])
  })

  it("starts with the best match while the user types", () => {
    expect(shown("st")).toEqual(["session:status", "session:stop"])
    expect(shown("st", { used: { "command:stop": 1 } })[0]).toBe("session:stop")
    expect(shown("stop", { used: { "command:status": 9 } })).toEqual(["session:stop"])
    expect(shown("re")).toEqual(["talk:regen", "skills:review"])
    expect(shown("info")).toEqual(["session:status"])
    expect(shown("lo")).toEqual(["more:deploy"])
    expect(shown("usr")).toEqual([])
  })

  it("keeps a package's command of a built-in name away from the page of the built-in one", () => {
    const own = command("status", { source: "package", origin: "demo" })
    const [entry] = arrangeCommands({ commands: [own], skills: [], needle: "status" }, { opens })
    expect(entry).toMatchObject({ group: "more", opens: null })
    expect(pickOutcome(entry, "/st")).toBe("fill")
  })
})

describe("pickOutcome", () => {
  const pick = (name, typed) =>
    pickOutcome(arrangeCommands({ ...INVENTORY, needle: name }, { opens })[0], typed)

  it("opens a page, runs what takes nothing, and leaves the rest to write on", () => {
    expect(pick("status", "/")).toBe("open")
    expect(pick("regen", "/re")).toBe("run")
    expect(pick("stop", "/st")).toBe("fill")
    expect(pick("btw", "/btw")).toBe("fill")
    expect(pick("review", "/review")).toBe("fill")
  })

  it("runs a command that was written out, by its name or an alias", () => {
    expect(pick("stop", "/stop")).toBe("run")
    expect(pick("deploy", "/Deploy")).toBe("run")
  })
})
