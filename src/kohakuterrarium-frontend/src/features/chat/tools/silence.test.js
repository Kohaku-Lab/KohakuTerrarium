// @vitest-environment node
import { describe, expect, it } from "vitest"

import { silenceOf, silenceText } from "./silence.js"

const t = (key, { service }) => `${key} ${service}`
const SINCE = Date.parse("2026-12-25T10:00:00Z")
const own = { service: "relay", waits_since: "2026-12-25T10:00:00Z", how: "silent", job: "" }
const child = { ...own, how: "thinks", job: "agent_1" }

describe("a request that a service has not begun to answer", () => {
  it("is that of the creature, or of the sub-agent that is asked for", () => {
    const chat = { silenceByTab: { root: [child, own] } }
    expect(silenceOf(chat, "root")).toEqual(own)
    expect(silenceOf(chat, "root", "agent_1")).toEqual(child)
    expect(silenceOf(chat, "root", "agent_2")).toBeNull()
    expect(silenceOf(chat, "other")).toBeNull()
  })

  it("says what is known of it and how long it is, never less than nothing", () => {
    expect(silenceText(own, t, SINCE + 65_000)).toBe("silence.silent relay · 1m 5s")
    expect(silenceText(child, t, SINCE - 5_000)).toBe("silence.thinks relay · 0s")
    expect(silenceText(null, t)).toBe("")
  })
})
