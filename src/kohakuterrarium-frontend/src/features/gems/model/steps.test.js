// @vitest-environment node
import { describe, expect, it } from "vitest"

import { doingText, stepsText } from "@/features/gems/model/steps"
import { translate } from "@/platform/i18n/i18n"

const t = (key, params) => translate("en", key, params)
const call = (name, args = {}, more = {}) => ({
  ...{ type: "tool", kind: "tool", name, args, status: "done" },
  ...more,
})
const text = (content) => ({ type: "text", content })
const answer = (...parts) => ({ role: "assistant", parts })

describe("the steps of a turn in words", () => {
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
