// @vitest-environment node
import { readdirSync } from "node:fs"

import { describe, expect, it } from "vitest"

import { doingText, firstWords, lastWords, stepsText } from "@/features/gems/model/steps"
import { translate } from "@/platform/i18n/i18n"

const t = (key, params) => translate("en", key, params)
const call = (name, args = {}, more = {}) => ({
  ...{ type: "tool", kind: "tool", name, args, status: "done" },
  ...more,
})
const text = (content) => ({ type: "text", content })
const answer = (...parts) => ({ role: "assistant", parts })

const SHIPPED = readdirSync("../kohakuterrarium/builtin_skills/tools")
  .map((file) => file.replace(".md", ""))
  .concat("wake_later", "drive_create", "group_drive")
  .concat(["look", "start", "send", "change", "set", "point", "work", "book"].map((n) => `kt_${n}`))

it("knows what a turn said before its first call, and nothing of one without calls", () => {
  const hello = answer(
    { type: "thinking", content: "Hm." },
    text("Hello."),
    call("read"),
    text("Done."),
  )
  expect(firstWords([{ role: "trigger" }, hello, answer(text("Later."))])).toBe("Hello.")
  expect(firstWords([answer(text("Hello.")), answer(call("read"))])).toBe("Hello.")
  expect(firstWords([answer(text("Hello."))])).toBe("")
  // Of its last words the diary has the beginning.
  expect(lastWords([hello, answer(text("Later on."), text(" "))], "Later")).toBe("Later on.")
  expect(lastWords([hello], "Later")).toBe("")
})

describe("the steps of a turn in words", () => {
  it("name no tool that KT ships", () => {
    const raw = SHIPPED.filter((name) => stepsText([call(name)], t).includes("Used " + name))
    expect(SHIPPED.length).toBeGreaterThan(50)
    expect(raw).toEqual([])
  })

  it.each([
    [
      [call("kt_work", { what: "Look at the trains", wake: "daily 17:00" })],
      "Put on the list: Look at the trains",
    ],
    [[call("kt_work", { item: "g1", what: "Bags", state: "done" })], "Finished: Bags"],
    [[call("kt_work", { wake: "in 40m" })], "Set when to wake next"],
    [
      [call("kt_book", { page: "Mum", text: "Birthday", due: "01-03" })],
      "Wrote down about you: Birthday",
    ],
    [[call("kt_book", { page: "Mum" })], "Looked up what it knows of you"],
    [[call("web_fetch", { url: "https://trains.example/a?b=1" })], "Opened trains.example"],
    [[call("read[0a1b2c]", '{"path": "D:\\\\work\\\\prices.xlsx"}')], "Read prices.xlsx"],
    [[call("browser_act"), call("browser_navigate")], "Used the browser"],
    [[call("explore", { task: "x" }, { kind: "subagent" })], "Had a helper work on it"],
    [[call("weather", { city: "Hualien" })], "Used weather"],
    [
      [call("kt_work", {}), call("bash"), call("grep"), call("info")],
      "Looked at the list, Ran a command, and 2 more",
    ],
    [
      [
        call("kt_book", { text: "Birthday" }),
        call("kt_book", { text: "Likes lilies" }),
        call("kt_book", { text: "Tea" }),
        call("memory", {}),
      ],
      "Wrote down about you: Birthday, Likes lilies, Looked through its notes, and 1 more",
    ],
    [[call("memory", { action: "write", name: "trains" })], "Made a note: trains"],
    // The card of a question says it already.
    [[call("ask", { title: "Which train?" })], ""],
    [[call("kt_start", {})], "Gave to others"],
  ])("%#", (calls, words) => expect(stepsText(calls, t)).toBe(words))

  it("say what runs now", () => {
    const now = (...rows) => doingText(rows, t)
    const running = { status: "running" }
    expect(now({ role: "user" })).toBe("Thinking")
    expect(now(answer(call("web_search", { query: "trains" }, running)))).toBe(
      "Looking on the web: trains",
    )
    expect(now(answer(call("bash")))).toBe("Thinking")
    expect(now(answer(call("bash"), text("There are")))).toBe("Writing")
  })
})
