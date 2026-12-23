import { describe, expect, it } from "vitest"

import { durationLabel, findJob, jobLine, jobList, jobText } from "./jobs"
import { waitingText } from "@/features/chat/tools/jobWaiting"

const call = (name, id, extra = {}) => ({
  type: "tool",
  kind: "tool",
  name,
  jobId: `${name}_${id}`,
  args: {},
  status: "done",
  ...extra,
})

const chat = {
  runningJobs: {
    python_aaaaaa11: { name: "python[aaaaaa]", type: "tool", tab: "scout", startedAt: 50 },
    agent_explore_1: { name: "explore", type: "subagent", tab: "lead", startedAt: 90 },
  },
  messagesByTab: {
    lead: [
      {
        role: "assistant",
        parts: [
          { type: "text", content: "hi" },
          call("read", "bbbbbb11"),
          call("bash", "cccccc11", { startedAt: 10, args: { command: "pytest\n-q" } }),
          call("bash", "dddddd11", { startedAt: 20, duration: 31, status: "error" }),
          call("explore", "eeeeee11", { startedAt: 5, kind: "subagent", status: "interrupted" }),
          call("grep", "ffffff11", { startedAt: 30 }),
          call("explore", "abcdef11", {
            startedAt: 1,
            kind: "subagent",
            status: "error",
            stopped: true,
          }),
          {
            ...call("explore", "x", { kind: "subagent", status: "running" }),
            jobId: "agent_explore_1",
            args: { task: "look" },
          },
        ],
      },
      { role: "bg_result", jobId: "bash_cccccc11", labels: ["bash[cccccc]"] },
      { role: "bg_result", jobId: "", labels: ["read[000000]", "grep[ffffff]"] },
    ],
    "ch:notes": [{ role: "channel", content: "x" }],
  },
}

describe("jobList", () => {
  it("lists what runs, newest first, by the name of the tool", () => {
    const { running } = jobList(chat)
    expect(running.map((j) => [j.name, j.sub, j.tab])).toEqual([
      ["explore", true, "lead"],
      ["python", false, "scout"],
    ])
    expect(running[0].part.args.task).toBe("look")
    expect(running[1].part).toBeUndefined()
  })

  it("says of a running job what it waits for", () => {
    const waitingFor = { name: "bash", about: "npm run dev" }
    const waiting = {
      runningJobs: { edit_1: { name: "edit", waitingFor }, read_1: { name: "read" } },
    }
    const t = (key, { name }) => `${key} ${name}`
    const said = (id) => waitingText(findJob(waiting, id), t)
    expect(said("edit_1")).toBe("chat.call.waitingFor bash · npm run dev")
    expect(said("read_1")).toBe("")
  })

  it("tells a call that never started from a failed one", () => {
    const part = { type: "tool", jobId: "bash_1", name: "bash", status: "error" }
    const stateOf = (extra) =>
      findJob({ messagesByTab: { lead: [{ parts: [{ ...part, ...extra }] }] } }, "bash_1").state
    expect(stateOf({ notStarted: true })).toBe("notStarted")
    expect(stateOf({})).toBe("error")
  })

  it("lists finished sub-agents, background work and long calls, but no small call and no running one", () => {
    const { finished } = jobList(chat)
    expect(finished.map((j) => [j.id, j.state])).toEqual([
      ["grep_ffffff11", "done"],
      ["bash_dddddd11", "error"],
      ["bash_cccccc11", "done"],
      ["explore_eeeeee11", "stopped"],
      ["explore_abcdef11", "stopped"],
    ])
  })

  it("finds any one job, small calls too, and follows it from running to finished", () => {
    expect(findJob(chat, "read_bbbbbb11")).toMatchObject({ state: "done", tab: "lead" })
    expect(findJob(chat, "agent_explore_1")).toMatchObject({ state: "running", sub: true })
    const ended = { ...chat, runningJobs: {} }
    ended.messagesByTab.lead[0].parts.at(-1).status = "done"
    expect(findJob(ended, "agent_explore_1")).toMatchObject({ state: "done", sub: true })
    expect(findJob(ended, "python_aaaaaa11")).toBeNull()
  })
})

describe("the text of a job", () => {
  it("shows one value alone and several by name", () => {
    expect(jobText({ args: { command: "ls -la" } })).toBe("ls -la")
    expect(jobText({ args: { path: "a.py", limit: 5, note: null } })).toBe("path: a.py\nlimit: 5")
    expect(jobLine({ args: { code: "\n\nimport os\nprint()" } })).toBe("import os")
    expect(jobText(undefined)).toBe("")
  })

  it("shows how long it took", () => {
    expect([null, 0, 0.44, 42, 59.7, 185].map(durationLabel)).toEqual([
      "",
      "0.0s",
      "0.4s",
      "42s",
      "1m 0s",
      "3m 5s",
    ])
  })
})
