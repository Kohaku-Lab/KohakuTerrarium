// PR2 "clear the way" payload wiring: editMessage/regenerate translate
// onBusy into the snake_case on_busy body field (on_jobs was removed with
// PR3 — background jobs follow the Claude Code model).
import { beforeEach, describe, expect, it, vi } from "vitest"

import api, { agentAPI } from "./api.js"

beforeEach(() => {
  vi.restoreAllMocks()
})

describe("agentAPI — clear-the-way payloads", () => {
  it("editMessage sends on_busy snake_case in the body", async () => {
    const post = vi.spyOn(api, "post").mockResolvedValue({ data: {} })
    await agentAPI.editMessage("s1", "c1", 0, "hello", {
      turnIndex: 1,
      userPosition: 0,
      requestId: "r1",
      onBusy: "clear",
    })
    const [url, body] = post.mock.calls[0]
    expect(url).toBe("/sessions/s1/creatures/c1/messages/0/edit")
    expect(body.on_busy).toBe("clear")
    expect("on_jobs" in body).toBe(false)
    expect(body.turn_index).toBe(1)
    expect(body.request_id).toBe("r1")
  })

  it("regenerate sends on_busy snake_case in the body", async () => {
    const post = vi.spyOn(api, "post").mockResolvedValue({ data: {} })
    await agentAPI.regenerate("s1", "c1", { turnIndex: 2, onBusy: "clear" })
    const [url, body] = post.mock.calls[0]
    expect(url).toBe("/sessions/s1/creatures/c1/regenerate")
    expect(body.on_busy).toBe("clear")
    expect("on_jobs" in body).toBe(false)
    expect(body.turn_index).toBe(2)
  })

  it("omits the fields when no policy is set", async () => {
    const post = vi.spyOn(api, "post").mockResolvedValue({ data: {} })
    await agentAPI.regenerate("s1", "c1", {})
    const [, body] = post.mock.calls[0]
    expect("on_busy" in body).toBe(false)
    expect("on_jobs" in body).toBe(false)
  })
})
