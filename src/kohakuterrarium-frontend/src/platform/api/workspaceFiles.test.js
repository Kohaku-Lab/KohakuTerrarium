import { beforeEach, describe, expect, it, vi } from "vitest"

const state = vi.hoisted(() => ({
  activeHost: null,
  sent: [],
  answer: null,
  get loginHost() {
    return this.activeHost
  },
}))
vi.mock("@/platform/hosts/hosts", () => ({ useHostsStore: () => state }))
vi.mock("axios", async (original) => {
  const { default: axios } = await original()
  const create = (options) =>
    axios.create({
      ...options,
      adapter: async (config) => {
        state.sent.push(config)
        if (state.answer) throw Object.assign(new Error("refused"), { response: state.answer })
        return { data: {}, status: 200, headers: {}, config }
      },
    })
  return { default: { ...axios, create } }
})

import { hostHeaders } from "./hostHeaders"
import { pearlsAPI } from "@/features/canvas/store/pearlsApi"
import { fileErrorText, readWorkspaceBlob, readWorkspaceText } from "./workspaceFiles"

const REMOTE = { url: "http://kt.lan:8001", token: "HOST", adminToken: "ADMIN", userToken: "USER" }
const SCOPE = { session: "s 1", creature: "c" }

describe("files and pearls of a creature", () => {
  beforeEach(() => Object.assign(state, { activeHost: null, sent: [], answer: null }))

  it.each([
    ["text", () => readWorkspaceText(SCOPE, "a.md"), "/api/files/read"],
    ["bytes", () => readWorkspaceBlob(SCOPE, "a.png"), "/api/files/raw"],
    [
      "a pearl",
      () => pearlsAPI.blob(SCOPE, "p", "v"),
      "/api/sessions/s%201/creatures/c/pearls/p/versions/v/content",
    ],
  ])("asks a remote host for %s with its credentials", async (_name, call, path) => {
    state.activeHost = REMOTE
    await call()
    expect(state.sent[0].url).toBe(`${REMOTE.url}${path}`)
    expect(state.sent[0].headers).toMatchObject(hostHeaders(REMOTE))
  })

  it("lets a large picture take the time it needs, and asks once for those who want it meanwhile", async () => {
    await readWorkspaceBlob(SCOPE, "a.png")
    await Promise.all([pearlsAPI.blob(SCOPE, "p", "v"), pearlsAPI.blob(SCOPE, "p", "v")])
    expect(state.sent.map((request) => request.timeout)).toEqual([0, 0])
    await pearlsAPI.blob(SCOPE, "p", "v")
    expect(state.sent).toHaveLength(3)
  })

  it.each([
    ["text", readWorkspaceText],
    ["bytes", readWorkspaceBlob],
  ])("says so when an account may not read %s", async (kind, read) => {
    const body = { detail: { error: "host_path_refused", message: "x" } }
    state.answer = {
      status: 403,
      headers: {},
      data: kind === "bytes" ? new Blob([JSON.stringify(body)]) : body,
    }
    const error = await read(SCOPE, "users/2/a").catch((e) => e)
    expect(fileErrorText(error, (key) => key)).toBe("chat.file.denied")
  })
})
