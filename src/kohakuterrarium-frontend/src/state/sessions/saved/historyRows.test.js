import { describe, expect, it } from "vitest"

import {
  awayOn,
  machineText,
  baseName,
  groupByProject,
  historyRow,
  originNode,
  resumeNode,
  sessionStatus,
  whenLabel,
} from "./historyRows"

const t = (key, params) => (params ? `${key}:${JSON.stringify(params)}` : key)

describe("history rows", () => {
  it("names who wrote the last message of a copy until its user writes one", () => {
    const copy = (asked) => ({ name: "a", given: { by: "mia", asked } })
    expect(historyRow(copy("tom")).lastUserBy).toBe("tom")
    expect(historyRow(copy("")).lastUserBy).toBe("")
    expect(historyRow({ name: "own", turn_count: 0 }).lastUserBy).toBe("")
  })

  it("labels by name, then summary, then what was said first, then recipe, never by the storage name's id", () => {
    const base = {
      name: "pair_3d736342ab",
      terrarium_name: "pair",
      agents: ["a", "b"],
      preview: "older prompt",
      last_user: "latest prompt",
    }
    const named = historyRow({ ...base, title: "Nightly triage", summary: "Triaging CI" })
    expect(named).toMatchObject({
      label: "Nightly triage",
      labelFrom: "title",
      recipe: "pair",
      line: "Triaging CI",
    })
    const summarized = historyRow({ ...base, summary: "Triaging CI" })
    expect(summarized).toMatchObject({
      label: "Triaging CI",
      labelFrom: "summary",
      line: "latest prompt",
    })
    const bare = historyRow(base)
    expect(bare).toMatchObject({
      label: "older prompt",
      labelFrom: "first",
      recipe: "pair",
      line: "latest prompt",
    })
    const shown = Object.entries(bare).filter(([k]) => k !== "key")
    expect(shown.some(([, v]) => String(v).includes("3d736342"))).toBe(false)
    // The name KT gave a team, that of a creature, is only for one nobody has spoken to.
    expect(historyRow({ ...base, kt_name: "ren" }).label).toBe("older prompt")
    const unspoken = historyRow({ ...base, preview: "", last_user: "", kt_name: "ren" })
    expect(unspoken).toMatchObject({ label: "ren", labelFrom: "recipe", recipe: "pair" })
    expect(historyRow({ name: "solo" })).toMatchObject({ label: "solo", line: "" })
    expect(historyRow({ name: "x", preview: "p" })).toMatchObject({ label: "p", line: "" })
    const cut = historyRow({
      name: "x",
      summary: "Refactor the session index…",
      last_user: "Refactor the session  index reconcile loop",
    })
    expect(cut.line).toBe("")
  })

  it("draws the summary and the latest prompt as plain text, and keeps the summary as written", () => {
    const summarized = historyRow({ name: "s", summary: "# Limiter **design**", last_user: "`go`" })
    expect(summarized).toMatchObject({ label: "Limiter design", line: "go" })
    expect(summarized.summaryText).toBe("# Limiter **design**")
    expect(historyRow({ name: "s", title: "# Mine", summary: "**Two**" })).toMatchObject({
      label: "# Mine",
      line: "Two",
    })
  })

  it("reads the status from stop reason and lifecycle", () => {
    expect(sessionStatus({ stop_reason: "crash" })).toBe("crashed")
    expect(sessionStatus({ stop_reason: "shutdown", lifecycle: { live: true } })).toBe("shutdown")
    expect(sessionStatus({ stop_reason: "away", lifecycle: { live: true } })).toBe("away")
    expect(sessionStatus({ stop_reason: "coming", lifecycle: { live: true } })).toBe("coming")
    expect(sessionStatus({ stop_reason: "elsewhere", lifecycle: { live: true } })).toBe("elsewhere")
    expect(sessionStatus({ stop_reason: null, lifecycle: { live: true } })).toBe("running")
    expect(sessionStatus({ stop_reason: "user", lifecycle: { live: false } })).toBe("")
    expect(sessionStatus({})).toBe("")
    const openIn = { text: "open in kt run", said: { de: "offen in kt run" } }
    expect(historyRow({ name: "s", stop_reason: "crash", open_in: openIn })).toMatchObject({
      status: "elsewhere",
      openIn,
    })
    expect(
      historyRow({ name: "s", turn_count: 4, last_reply: " ok ", stop_reason: "crash" }),
    ).toMatchObject({ turns: 4, lastReply: "ok", status: "crashed" })
  })

  it("says of each part of a team why it did not come back", () => {
    const why = { error: "in use", again_at: 1700000000, path: "/s/b" }
    const parts = [
      { name: "a", node_id: "_host", agents: ["ada"] },
      { name: "b", node_id: "desk", agents: ["bob", "cy"], return_failed: why },
    ]
    const told = { error: "in use", againAt: 1700000000000, path: "/s/b" }
    expect(historyRow({ name: "a", parts }).notBack).toEqual([{ ...told, who: "bob, cy · desk" }])
    expect(historyRow({ name: "b", node_id: "desk", return_failed: why }).notBack).toEqual([
      { ...told, who: "" },
    ])
    expect(historyRow({ name: "a" }).notBack).toEqual([])
  })

  it("keeps the session's shape: config, members, folder, forks", () => {
    const row = historyRow({
      name: "team_ab12",
      terrarium_name: "My team",
      config_type: "terrarium",
      config_path: "@kt-biome/terrariums/swe_team/",
      agents: ["a", "b", "c"],
      pwd: "C:\\work\\project",
      preview: [{ type: "text", text: "fix the bug" }],
      forked_children: ["x", "y"],
      has_vector_index: true,
    })
    expect(row).toMatchObject({
      key: "team_ab12",
      label: "fix the bug",
      recipe: "My team",
      config: "swe_team",
      agents: 3,
      pwdName: "project",
      preview: "fix the bug",
      forks: 2,
      hasVectorIndex: true,
    })
    // Who left the session is in its agents, and does not count.
    const smaller = historyRow({ name: "s", agents: ["a", "b", "c"], creatures: ["a", "Bea"] })
    expect(smaller).toMatchObject({ agents: 2, agentNames: ["a", "Bea"] })
    expect(historyRow({ name: "solo", config_type: "agent" })).toMatchObject({
      label: "solo",
      config: "",
      agents: 0,
      preview: "",
    })
  })

  it("resumes on the picked machine, else where it last ran, else the host", () => {
    expect(originNode({ on_node: "w1", home_node: "w2" })).toBe("w1")
    expect(originNode({ home_node: "w2" })).toBe("w2")
    expect(resumeNode({ node_id: "w3" }, "")).toBe("w3")
    expect(resumeNode({ node_id: "w3" }, "w9")).toBe("w9")
    expect(resumeNode({}, "")).toBe("_host")
    // Each part of a team goes on where it was, unless none of its machines is there.
    const team = { node_id: "w3", parts: [{ node_id: "w3" }, { node_id: "w4" }] }
    expect(resumeNode(team, "", ["w4"])).toBe("")
    expect(resumeNode(team, "")).toBe("")
    expect(resumeNode(team, "", [])).toBe("w3")
    expect(resumeNode(team, "w9", ["w4"])).toBe("w9")
    team.parts[1] = { node_id: "", state: "gone" }
    expect(resumeNode(team, "", [])).toBe("w3")
    expect(baseName("/a/b/")).toBe("b")
    expect(baseName("")).toBe("")
  })

  it("says when by calendar day, not by elapsed hours", () => {
    const now = new Date(2026, 9, 9, 0, 30)
    expect(whenLabel(new Date(2026, 9, 8, 23, 50).toISOString(), t, now)).toBe("sessions.yesterday")
    expect(whenLabel(new Date(2026, 9, 9, 0, 10).toISOString(), t, now)).not.toContain("sessions.")
    expect(whenLabel(new Date(2026, 9, 5, 12).toISOString(), t, now)).toBe(
      'sessions.daysAgo:{"count":4}',
    )
    expect(whenLabel(new Date(2026, 8, 1).toISOString(), t, now)).not.toContain("sessions.")
    expect(whenLabel("", t, now)).toBe("")
    expect(whenLabel("not a date", t, now)).toBe("")
  })
})

describe("history rows and projects", () => {
  it("knows the session a Gem lives in", () => {
    expect(historyRow({ name: "a", kept_by: { kind: "gem", id: "ruby" } }).gemId).toBe("ruby")
    expect(historyRow({ name: "a", kept_by: null }).gemId).toBe("")
  })

  it("calls one that Studio raises by its creature, not by the files it lies in", () => {
    const studio = { creature: "tea-friend", folder: "/w/creatures/a1", part: "trial", now: true }
    const made = { name: "raising_a1", config_path: "/w/creatures/a1", pwd: "/kt/raising/a1/works" }
    const row = historyRow({ ...made, studio })
    expect([row.studio, row.config, row.chip, row.pwdName]).toEqual([studio, "", "", ""])
    expect(historyRow(made).pwdName).toBe("works")
  })

  it("shows what a Gem said last, and never the notes that wake it", () => {
    const woken = {
      name: "gem_ab12",
      agents: ["Ruby"],
      kept_by: { kind: "gem", id: "ruby" },
      preview: "[timer] You wake up.",
      last_user: "[timer] You wake up again.",
      last_reply: "Tidied two folders.",
      summary: "[timer] You wake up.",
      summary_source: "heuristic",
    }
    expect(historyRow(woken)).toMatchObject({
      label: "Ruby",
      line: "Tidied two folders.",
      asked: "",
      summary: "",
      summaryFrom: "",
    })
    const named = historyRow({ ...woken, summary: "Tidying", summary_source: "model" })
    expect(named).toMatchObject({ label: "Tidying", summaryFrom: "model" })
  })

  it("names who asked last in a copy when that was not the reader", () => {
    const given = { kind: "session", by: "mira", asked: "mira" }
    expect(historyRow({ name: "a", given }).lastUserBy).toBe("mira")
    expect(historyRow({ name: "a", given: { ...given, asked: "" } }).lastUserBy).toBe("")
  })

  it("quotes a pressed yes or no in the words of the page, other words as they are", () => {
    const quoted = (last_user) => historyRow({ name: "a", last_user }, (key) => key).lastUser
    expect(quoted("no, or not now\nlater")).toBe("question.saidNo · later")
    expect(quoted("yes")).toBe("question.saidYes")
    expect(quoted("yesterday was better")).toBe("yesterday was better")
  })

  it("names who started a session for the user", () => {
    expect(historyRow({ name: "a", started_by: "claude" }).startedBy).toBe("claude")
    expect(historyRow({ name: "a" }).startedBy).toBe("")
  })

  it("carries the project the server put the session in, and none when it has none", () => {
    const r = historyRow({ name: "s", pwd: "/w/app/sub", project: { id: "p1", name: "App" } })
    expect(r.projectId).toBe("p1")
    expect(r.projectName).toBe("App")
    expect(r.pwdName).toBe("sub")
    const one = historyRow({ name: "u", project: { id: "p2", name: "src", above: "shop" } })
    expect(one.projectName).toBe("src (shop)")
    const loose = historyRow({ name: "t", pwd: "/tmp/x", project: null })
    expect(loose.projectId).toBe("")
    expect(loose.projectName).toBe("")
  })

  it("groups a page by project in first-seen order, rows in no project under an empty id", () => {
    const rows = [
      { key: "a", projectId: "p1", projectName: "App" },
      { key: "b", projectId: "", projectName: "" },
      { key: "c", projectId: "p2", projectName: "Lib" },
      { key: "d", projectId: "p1", projectName: "App" },
    ]
    const groups = groupByProject(rows)
    expect(groups.map((g) => [g.id, g.name, g.rows.map((r) => r.key)])).toEqual([
      ["p1", "App", ["a", "d"]],
      ["", "", ["b"]],
      ["p2", "Lib", ["c"]],
    ])
    expect(groupByProject([])).toEqual([])
  })

  it("tells what a machine kept after another one took the session from an ordinary fork", () => {
    const copy = {
      name: "s-fork-1",
      title: "Notes (desk)",
      node_id: "lab-pc",
      parent_session_id: "s",
      kept_from: "desk",
    }
    expect(historyRow(copy)).toMatchObject({ keptFrom: "desk", forkedFrom: "s" })
    expect(historyRow({ ...copy, title: "Another try" }).keptFrom).toBe("desk")
    const fork = { ...copy, node_id: "desk", kept_from: "" }
    expect(historyRow(fork).keptFrom).toBe("")
  })
})

it.each([
  ["the machine of one session", { node_id: "bay", stop_reason: "away" }, "bay"],
  [
    "only those of a team that are away",
    {
      stop_reason: "away",
      parts: [
        { node_id: "", stop_reason: "user" },
        { node_id: "bay", stop_reason: "away" },
        { node_id: "box", stop_reason: "away" },
      ],
    },
    "bay, box",
  ],
  [
    "the machine its running team goes on without",
    {
      lifecycle: { live: true },
      parts: [{ node_id: "bay" }, { node_id: "box", stop_reason: "away" }],
    },
    "box",
  ],
  ["nobody, stopped by the user", { node_id: "bay", stop_reason: "user" }, ""],
])("waits for %s", (_what, session, machines) => {
  expect(awayOn(historyRow({ name: "s", ...session }))).toBe(machines)
})

it("names the machine a session runs on now, else the last one, never the server's own", () => {
  const said = (row) => machineText(row, (key, { node }) => `${key.split(".").pop()} ${node}`)
  expect(said({ node: "desk" })).toBe("onNode desk")
  expect(said({ node: "desk", live: { node_id: "laptop" } })).toBe("onNode laptop")
  expect(said({ node: "desk", live: { node_id: "_host" } })).toBe("")
  expect(said({ node: "" })).toBe("")
  const team = (...nodes) => ({ node: "", parts: nodes.map((node_id) => ({ node_id })) })
  expect(said(team("desk", ""))).toBe("alsoOnNode desk")
  expect(said(team("desk", "laptop"))).toBe("onNode desk, laptop")
})
