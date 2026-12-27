import { describe, expect, it } from "vitest"

import { workFolders } from "@/features/files/workFolders"

import { turnChanges } from "./changesOf"
import { callHunks, endsTurn, folderRows, turnPaths, writtenFiles } from "./turnPaths"
import { fullPath, pathBelow } from "@/features/files/paths"

const call = (name, args, extra = {}) => ({ type: "tool", name, args, status: "done", ...extra })
const says = (...parts) => ({ role: "assistant", parts })
const user = (extra = {}) => ({ role: "user", content: "go", ...extra })

const instance = {
  pwd: "C:\\work\\app",
  creatures: [
    { name: "lead", pwd: "C:\\work\\app", home_node: "_host" },
    { name: "worker", pwd: "c:/work/app/", home_node: "_host" },
    { name: "far", pwd: "/srv/app", home_node: "node-2" },
  ],
}

describe("changes", () => {
  it("makes one path of its spellings and shows it below its folder", () => {
    expect(fullPath("C:\\work\\app", "src/../lib/./a.py")).toBe("C:/work/app/lib/a.py")
    expect(fullPath("/srv/app", "/etc/x")).toBe("/etc/x")
    expect(fullPath("/", "src/a.py")).toBe("/src/a.py")
    expect(fullPath("\\\\box\\share", "a")).toBe("//box/share/a")
    expect(pathBelow("c:\\WORK\\app", "C:/work/app/lib/a.py")).toBe("lib/a.py")
    expect(pathBelow("/srv/app", "/srv/application/a")).toBe("/srv/application/a")
    expect(pathBelow("", "/a")).toBe("/a")
    expect(pathBelow("/", "/a/b")).toBe("a/b")
  })

  it("asks once for creatures that share a folder on one machine", () => {
    expect(workFolders(instance).map((f) => [f.node, f.creature, f.creatures])).toEqual([
      ["_host", "lead", ["lead", "worker"]],
      ["node-2", "far", ["far"]],
    ])
  })

  it("knows who wrote a file, sub-agents included, and leaves out what failed or only read", () => {
    const files = writtenFiles(
      {
        _rootSourceName: "lead",
        messagesByTab: {
          root: [
            says(
              call("write", { path: "a.py", content: "1" }),
              call("read", { path: "r.py" }),
              call("edit", { path: "no.py", old: "a", new: "b" }, { status: "error" }),
              call("write", { path: "b.py", content: "2" }),
            ),
          ],
          worker: [
            says({
              type: "tool",
              name: "agent_fix",
              status: "done",
              children: [call("edit", { path: "C:/work/app/A.py", old: "1", new: "3" })],
            }),
          ],
          "ch:notes": [says(call("write", { path: "c.py", content: "" }))],
        },
      },
      instance,
    )
    expect([...files.values()].map((f) => [f.path, f.who])).toEqual([
      ["C:/work/app/b.py", ["lead"]],
      ["C:/work/app/a.py", ["lead", "worker"]],
    ])
  })

  it("names the commands of a turn whose changes are not known, not those the user refused", () => {
    const denied = "permgate: tool bash blocked by user (deny)."
    const turn = [
      user(),
      says(
        call("bash", { command: "make" }, { result: "ok" }),
        call("bash", { command: "ls" }, { result: "a", resultMeta: { only_reads: true } }),
        call("bash", { command: "rm x" }, { status: "error", result: denied }),
      ),
    ]
    expect(turnChanges(turn, 1).commands).toEqual(["make"])
  })

  it("lists what was written first, also when no difference is left, and the rest after it", () => {
    const folder = workFolders(instance)[0]
    const written = new Map([
      ["c:/work/app/src/a.py", { path: "C:/work/app/src/a.py", who: ["lead"], calls: [] }],
      ["c:/work/app/done.py", { path: "C:/work/app/done.py", who: ["worker"], calls: [] }],
      ["/srv/app/x", { path: "/srv/app/x", who: ["far"], calls: [] }],
    ])
    const { here, other } = folderRows(
      folder,
      {
        root: "C:\\work",
        files: [
          { path: "app/src/a.py", status: "modified", added: 2, removed: 1 },
          { path: "notes.md", status: "added", added: 1, removed: 0 },
        ],
      },
      written,
    )
    expect(here.map((r) => [r.name, r.folder, r.status, r.added, r.who])).toEqual([
      ["done.py", "app", "written", null, ["worker"]],
      ["a.py", "app/src", "modified", 2, ["lead"]],
    ])
    expect(other.map((r) => [r.path, r.folder])).toEqual([["C:/work/notes.md", ""]])
  })

  it("finds the end of a turn and what the turn wrote, not the one before", () => {
    const messages = [
      user(),
      says(call("write", { path: "old.py", content: "" })),
      user(),
      says(call("write", { path: "a.py", content: "" }), call("write", { path: "b.py" })),
      user({ injectedMidTurn: true }),
      says(call("edit", { path: "./a.py", old: "x", new: "y" })),
      { role: "bg_result" },
    ]
    expect(messages.map((_, i) => endsTurn(messages, i, false))).toEqual([
      false,
      true,
      false,
      false,
      false,
      true,
      false,
    ])
    expect(endsTurn(messages, 5, true)).toBe(false)
    expect(endsTurn(messages, 1, true)).toBe(true)
    expect(turnPaths(messages, 5, "/w")).toEqual(["/w/a.py", "/w/b.py"])
    expect(turnPaths(messages, 1, "/w")).toEqual(["/w/old.py"])
    // It goes on in another folder now; the file is where it was written.
    const change = { id: "c", path: "/far/old.py" }
    const moved = [user(), says({ ...call("write", { path: "old.py" }), resultMeta: { change } })]
    expect(turnPaths(moved, 1, "/w")).toEqual(["/far/old.py"])
  })

  it("rebuilds a change from the calls of every write tool", () => {
    const hunks = callHunks([
      call("write", { path: "a", content: "one\ntwo" }),
      call("edit", JSON.stringify({ path: "a", old: "one", new: "1" })),
      call("edit", { path: "a", diff: "@@ -2 +2 @@ f\n-two\n+2" }),
      call("multi_edit", {
        path: "a",
        edits: [
          { old: "1", new: "I" },
          { old: "2", new: "2" },
        ],
      }),
      call("edit", "{broken"),
    ])
    expect(hunks.map((h) => [h.header, h.lines.map((l) => l.kind[0] + l.text).join(",")])).toEqual([
      ["write", "aone,atwo"],
      ["edit", "rone,a1"],
      ["f", "rtwo,a2"],
      ["multi_edit", "r1,aI"],
    ])
  })
})
