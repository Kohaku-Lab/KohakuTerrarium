import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/features/canvas/store/pearlsApi", () => ({ pearlsAPI: { failed: vi.fn() } }))

import { createPageErrors } from "./pageErrors.js"
import { pearlsAPI } from "./pearlsApi.js"

const scope = { session: "g1", creature: "c1" }
const error = (message, extra = {}) => ({ message, line: 2, sent: false, ...extra })
const said = () =>
  pearlsAPI.failed.mock.calls.map(([, id, version, errors]) => [
    id,
    version,
    errors.map((one) => one.message),
  ])
const wait = () => vi.advanceTimersByTimeAsync(400)

let reporter, runs
const page = (id = "w1") => reporter.of(id, () => runs)
beforeEach(() => {
  vi.useFakeTimers()
  pearlsAPI.failed.mockReset()
  pearlsAPI.failed.mockResolvedValue(true)
  reporter = createPageErrors()
  runs = { scope, versionId: "v1", document: "v1" }
})
afterEach(() => vi.useRealTimers())

describe("page errors", () => {
  it("are told together, each once wherever the page is shown, and few of one version", async () => {
    const [side, chat] = [page(), page()]
    for (const one of ["a", "a", "b"]) side.failed(error(one))
    chat.failed(error("a"))
    page("w2").failed(error("a", { line: 0 }))
    expect(side.told()).toBe(false)
    await wait()
    expect(pearlsAPI.failed.mock.calls[0]).toEqual([
      scope,
      "w1",
      "v1",
      [
        { message: "a", line: 2 },
        { message: "b", line: 2 },
      ],
    ])
    expect(said()[1]).toEqual(["w2", "v1", ["a"]])
    expect(side.told() && chat.told()).toBe(true)
    for (let i = 0; i < 20; i++) side.failed(error(`tick ${i}`))
    await wait()
    expect(said()[2]).toEqual(["w1", "v1", ["tick 0", "tick 1", "tick 2"]])
    side.failed(error("later"))
    await wait()
    expect(said()).toHaveLength(3)
  })

  it("belong to the version that failed", async () => {
    const side = page()
    side.failed(error("old"))
    runs = { scope, versionId: "v2", document: "v2" }
    side.failed(error("old"))
    expect(said()).toEqual([["w1", "v1", ["old"]]])
    await wait()
    expect(said()[1]).toEqual(["w1", "v2", ["old"]])
    expect(side.told()).toBe(true)
    runs = { scope, versionId: "v3", document: "v3" }
    expect(side.told()).toBe(false)
  })

  it("are not claimed to be told when they are not, and tried again", async () => {
    const side = page()
    pearlsAPI.failed.mockRejectedValueOnce(new Error("offline")).mockResolvedValueOnce(false)
    for (const told of [false, false]) {
      side.failed(error("a"))
      await wait()
      expect(side.told()).toBe(told)
    }
    expect(said()).toHaveLength(2)
  })

  it("stay here when a waiting call got them or nothing is to be told", async () => {
    const side = page()
    side.failed(error("a", { sent: true }))
    expect(side.told()).toBe(true)
    runs = null
    side.failed(error("b"))
    expect(side.told()).toBe(false)
    await wait()
    expect(said()).toEqual([])
  })

  it("are sent at once when the session is left", () => {
    page().failed(error("a"))
    reporter.flush()
    expect(said()).toHaveLength(1)
  })
})
