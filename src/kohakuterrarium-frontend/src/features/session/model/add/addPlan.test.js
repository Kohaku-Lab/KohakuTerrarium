import { describe, expect, it } from "vitest"

import {
  NEW,
  buildAddPlan,
  emptyAddForm,
  isValidName,
  joinedChannels,
  suggestName,
  toggleIn,
  usedNewChannels,
  validateAddForm,
} from "./addPlan"

const ctx = { creatures: ["root", "swe"], channels: ["tasks", "team"] }
const form = (kind, patch = {}) => ({ ...emptyAddForm(kind), ...patch })

describe("a creature on another machine", () => {
  const there = { name: "rev", configPath: "/desk/rev", machine: "desk", pwd: "/desk/work" }

  it("starts there and comes in by its first channel, then gets the rest", () => {
    const steps = buildAddPlan(
      form("creature", {
        ...there,
        listen: ["tasks"],
        send: ["tasks"],
        outputTo: "root",
      }),
      ctx.creatures,
    )
    expect(steps).toEqual([
      {
        op: "startThere",
        body: { config_path: "/desk/rev", name: "rev", pwd: "/desk/work", on_node: "desk" },
      },
      { op: "join", creature: NEW, channel: "tasks", direction: "listen" },
      { op: "wire", creature: NEW, channel: "tasks", direction: "send" },
      { op: "addOutput", from: NEW, to: "root" },
    ])
  })

  it("needs a folder and a channel, and is offered one of the session or a new one", () => {
    expect(validateAddForm(form("creature", { ...there, pwd: " " }), ctx)).toEqual({
      pwd: "add.err.pwdRequired",
      newChannels: "add.err.joinsByChannel",
    })
    for (const channels of [ctx.channels, []]) {
      const filled = { ...there, ...joinedChannels(form("creature", there), channels) }
      expect(validateAddForm(form("creature", filled), { ...ctx, channels })).toEqual({})
    }
    expect(joinedChannels(form("creature", { ...there, send: ["team"] }), ctx.channels)).toEqual({})
  })
})

describe("validateAddForm", () => {
  it("accepts a complete creature form and flags each missing or bad field", () => {
    expect(validateAddForm(form("creature", { name: "rev", configPath: "@pkg/rev" }), ctx)).toEqual(
      {},
    )
    expect(validateAddForm(form("creature"), ctx)).toEqual({
      name: "add.err.nameRequired",
      config: "add.err.configRequired",
    })
    expect(validateAddForm(form("creature", { name: "rev", configPath: "   " }), ctx).config).toBe(
      "add.err.configRequired",
    )
    expect(validateAddForm(form("creature", { name: "swe", configPath: "p" }), ctx).name).toBe(
      "add.err.nameTaken",
    )
    expect(
      validateAddForm(form("creature", { name: "-bad name", configPath: "p" }), ctx).name,
    ).toBe("add.err.nameFormat")
    expect(validateAddForm(form("inline", { name: "x", configYaml: "  " }), ctx).config).toBe(
      "add.err.yamlRequired",
    )
  })

  it("validates only new channels the creature uses, so an unused one cannot lock the form", () => {
    const base = { name: "rev", configPath: "p" }
    expect(
      validateAddForm(form("creature", { ...base, newChannels: ["team"], listen: ["team"] }), ctx)
        .newChannels,
    ).toBe("add.err.channelName")
    expect(validateAddForm(form("creature", { ...base, newChannels: ["bad name"] }), ctx)).toEqual(
      {},
    )
    expect(
      validateAddForm(
        form("creature", { ...base, newChannels: ["bad name"], send: ["bad name"] }),
        ctx,
      ).newChannels,
    ).toBe("add.err.channelName")
  })

  it("flags output targets and members no longer in the session", () => {
    const base = { name: "rev", configPath: "p" }
    expect(validateAddForm(form("creature", { ...base, outputTo: "ghost" }), ctx).outputTo).toBe(
      "add.err.unknownTarget",
    )
    expect(
      validateAddForm(form("creature", { ...base, inputsFrom: ["ghost"] }), ctx).inputsFrom,
    ).toBe("add.err.unknownTarget")
    expect(validateAddForm(form("channel", { name: "x", listeners: ["ghost"] }), ctx).members).toBe(
      "add.err.unknownTarget",
    )
    expect(validateAddForm(form("creature", { ...base, send: ["gone"] }), ctx).newChannels).toBe(
      "add.err.unknownChannel",
    )
  })

  it("validates the terrarium and channel kinds on their own fields", () => {
    expect(validateAddForm(form("terrarium"), ctx)).toEqual({ config: "add.err.recipeRequired" })
    expect(validateAddForm(form("channel", { name: "tasks" }), ctx)).toEqual({
      name: "add.err.channelTaken",
    })
    expect(validateAddForm(form("channel", { name: "findings" }), ctx)).toEqual({})
  })

  it("takes creature and channel names written in any script", () => {
    expect(
      validateAddForm(
        form("creature", {
          name: "审查员",
          configPath: "p",
          newChannels: ["发现"],
          listen: ["发现"],
        }),
        ctx,
      ),
    ).toEqual({})
    expect(validateAddForm(form("channel", { name: "レビュー" }), ctx)).toEqual({})
    expect(validateAddForm(form("channel", { name: "审查 员" }), ctx)).toEqual({
      name: "add.err.nameFormat",
    })
  })
})

describe("buildAddPlan", () => {
  it("adds the creature, creates used new channels, then wires channels and outputs to it", () => {
    const steps = buildAddPlan(
      form("creature", {
        name: " rev ",
        configPath: " @pkg/rev ",
        newChannels: ["findings", "unused"],
        listen: ["tasks", "findings"],
        send: ["team"],
        outputTo: "root",
        inputsFrom: ["swe"],
      }),
    )
    expect(steps).toEqual([
      { op: "addCreature", body: { name: "rev", config_path: "@pkg/rev" } },
      { op: "addChannel", name: "findings", description: "" },
      { op: "wire", creature: NEW, channel: "tasks", direction: "listen" },
      { op: "wire", creature: NEW, channel: "findings", direction: "listen" },
      { op: "wire", creature: NEW, channel: "team", direction: "send" },
      { op: "addOutput", from: NEW, to: "root" },
      { op: "addOutput", from: "swe", to: NEW },
    ])
    expect(JSON.stringify(steps)).not.toMatch(/privileged|start/)
  })

  it("puts everybody of the session into a channel that comes with the creature", () => {
    const joining = form("creature", {
      name: "rev",
      configPath: "p",
      newChannels: ["findings"],
      listen: ["tasks", "findings"],
    })
    const wires = buildAddPlan(joining, ["root", "swe"]).filter((s) => s.op === "wire")
    const on = (channel, direction) =>
      wires.filter((s) => s.channel === channel && s.direction === direction).map((s) => s.creature)
    expect(on("findings", "listen")).toEqual(["root", "swe", NEW])
    expect(on("findings", "send")).toEqual(["root", "swe"])
    expect(on("tasks", "listen")).toEqual([NEW])
  })

  it("sends inline YAML instead of a path for the inline kind", () => {
    const [step] = buildAddPlan(form("inline", { name: "x", configYaml: "system_prompt: hi" }))
    expect(step).toEqual({
      op: "addCreature",
      body: { name: "x", config_yaml: "system_prompt: hi" },
    })
  })

  it("merges a recipe, or creates a channel and wires its members", () => {
    expect(buildAddPlan(form("terrarium", { recipePath: " /r " }))).toEqual([
      { op: "applyRecipe", configPath: "/r" },
    ])
    expect(
      buildAddPlan(
        form("channel", {
          name: "findings",
          description: " notes ",
          listeners: ["root"],
          senders: ["swe"],
        }),
      ),
    ).toEqual([
      { op: "addChannel", name: "findings", description: "notes" },
      { op: "wire", creature: "root", channel: "findings", direction: "listen" },
      { op: "wire", creature: "swe", channel: "findings", direction: "send" },
    ])
  })
})

describe("helpers", () => {
  it("suggests a valid unused name from a config name, path or file name", () => {
    expect(suggestName("reviewer", [])).toBe("reviewer")
    expect(suggestName("swe", ["swe", "swe-2"])).toBe("swe-3")
    expect(suggestName("@kt-biome/creatures/my agent", [])).toBe("my-agent")
    expect(suggestName("C:\\work\\creatures\\critic\\", [])).toBe("critic")
    expect(suggestName("reviewer.yaml", [])).toBe("reviewer")
    expect(suggestName("", [])).toBe("creature")
  })

  it("keeps letters of any script in a suggested name", () => {
    expect(suggestName("C:\\work\\creatures\\审查员", [])).toBe("审查员")
    expect(suggestName("-审查 员.yaml", [])).toBe("审查-员")
    expect(suggestName("审查员", ["审查员"])).toBe("审查员-2")
    expect(suggestName("🤖", [])).toBe("creature")
    const long = suggestName(`a${"𠮷".repeat(80)}`, [])
    expect([...long]).toHaveLength(56)
    expect(isValidName(long)).toBe(true)
  })

  it("accepts letters and digits of any script, and nothing else new", () => {
    const accepted = [
      "卸载并充",
      "レビュー担当",
      "검토자",
      "Prüfer",
      "ผู้ตรวจ",
      "２号",
      "字".repeat(64),
    ]
    const rejected = [
      "审查 员",
      "审查/员",
      "审查:员",
      "审查#员",
      "-审查",
      "🤖",
      "\u0301a",
      "字".repeat(65),
    ]
    expect(accepted.filter((name) => !isValidName(name))).toEqual([])
    expect(rejected.filter(isValidName)).toEqual([])
  })

  it("checks names, lists used new channels, and toggles without mutating", () => {
    expect([
      isValidName("a.b-c_1"),
      isValidName("-x"),
      isValidName("a b"),
      isValidName(""),
    ]).toEqual([true, false, false, false])
    expect(usedNewChannels({ newChannels: ["a", "b"], listen: ["b"], send: [] })).toEqual(["b"])
    const list = ["a"]
    expect(toggleIn(list, "b")).toEqual(["a", "b"])
    expect(toggleIn(list, "a")).toEqual([])
    expect(list).toEqual(["a"])
  })
})
