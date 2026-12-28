import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import api from "@/platform/api/api"
import { useHostsStore } from "@/platform/hosts/hosts"
import { useLocaleStore } from "@/platform/i18n/locale"
import { connectEvents, setupAPI } from "@/state/setup/setupApi"
import { keepView, setup } from "@/state/setup/state"

const encoder = new TextEncoder()
const body = (chunks) =>
  new ReadableStream({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(chunk)
      controller.close()
    },
  })

async function all(events) {
  const seen = []
  for await (const event of events) seen.push(event)
  return seen
}

beforeEach(() => setActivePinia(createPinia()))
afterEach(() => vi.unstubAllGlobals())

describe("connectEvents", () => {
  it("reads one event per line, wherever the network cuts them", async () => {
    const bytes = encoder.encode(
      '{"type":"check","text":"模型"}\n\n{"type":"ping"}\n{"type":"done"}',
    )
    const fetch = vi.fn(async () => new Response(body([bytes.slice(0, 26), bytes.slice(26)])))
    vi.stubGlobal("fetch", fetch)
    useLocaleStore().locale = "zh-TW"
    const events = await all(connectEvents({ kind: "key", key: "k" }))
    expect(events).toEqual([{ type: "check", text: "模型" }, { type: "ping" }, { type: "done" }])
    const [url, options] = fetch.mock.calls[0]
    expect(url).toBe("/api/setup/connect?lang=zh-TW")
    expect(JSON.parse(options.body)).toEqual({ kind: "key", key: "k" })
  })

  it("goes to the chosen host with its login, and never puts the key in the address", async () => {
    const fetch = vi.fn(async () => new Response(body([])))
    vi.stubGlobal("fetch", fetch)
    const hosts = useHostsStore()
    const id = hosts.addHost({ name: "box", url: "http://box:8001", token: "tok" })
    hosts.setActive(id)
    await all(connectEvents({ kind: "key", key: "secret-key" }))
    const [url, options] = fetch.mock.calls[0]
    expect(url).toMatch(/^http:\/\/box:8001\/api\/setup\/connect/)
    expect(url).not.toContain("secret-key")
    expect(options.headers["X-KT-Host-Token"]).toBe("tok")
  })

  it("says what the server said when it refuses", async () => {
    const refused = new Response('{"detail":"Admin only"}', { status: 403 })
    vi.stubGlobal("fetch", async () => refused)
    await expect(all(connectEvents({ kind: "key" }))).rejects.toThrow("Admin only")
  })
})

it("keeps what was just asked for when a search from before the press answers after it", async () => {
  const view = (more) => ({
    audience: "owner",
    installs: [],
    starter: { state: "missing" },
    ...more,
  })
  const row = { id: "kt-biome", state: "installing" }
  let answer
  vi.spyOn(api, "post").mockImplementation((path) =>
    path === "/setup/detect"
      ? new Promise(
          (done) => (answer = () => done({ data: view({ searched: true, found: ["codex"] }) })),
        )
      : Promise.resolve({ data: { installs: [row] } }),
  )
  keepView(view({ searched: false }))
  const search = setupAPI.detect().then(keepView)
  setup.view = { ...setup.view, ...(await setupAPI.install("kt-biome")) }
  answer()
  await search
  expect(setup.view).toMatchObject({ found: ["codex"], installs: [row] })
  vi.restoreAllMocks()
})
