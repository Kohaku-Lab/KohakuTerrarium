import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeAll, beforeEach, describe, expect, it, vi } from "vitest"

import { install, offer, ownerView, said, source } from "@/features/setup/testing"

const api = vi.hoisted(() => ({
  view: vi.fn(),
  detect: vi.fn(),
  approvals: vi.fn(),
  dismiss: vi.fn(async () => {}),
  code: vi.fn(async () => {}),
  install: vi.fn(),
  endAttempt: vi.fn(async () => {}),
  installs: vi.fn(),
  stopInstall: vi.fn(),
}))
const wire = vi.hoisted(() => ({ requests: [], scripts: [], signals: [], followed: [] }))
const sessions = vi.hoisted(() => ({
  lessons: vi.fn(async () => {}),
}))

vi.mock("@/state/setup/setupApi", () => ({
  setupAPI: api,
  async *connectEvents(request, signal) {
    wire.requests.push(request)
    wire.signals.push(signal)
    yield { type: "attempt", attempt: "a1" }
    for (const event of wire.scripts.shift() || []) yield await event
  },
  async *followEvents() {
    wire.followed.push(wire.followed.length)
    for (const event of wire.scripts.shift() || []) yield await event
  },
}))
const accept = vi.hoisted(() => vi.fn(async () => {}))
vi.mock("@/state/audit/audit", () => ({ useAuditStore: () => ({ accept }) }))
vi.mock("@/features/setup/sessions", () => ({
  openTutorial: sessions.lessons,
  errorOf: (error) => error.message,
}))

const lessons = vi.hoisted(() => ({
  get: vi.fn(async () => ({ data: { new: false, way: "", seen: [] } })),
  post: vi.fn(),
}))
vi.mock("@/platform/api/api", () => ({ default: lessons }))

import { kept } from "@/features/pointing/lessons/kept"
import SetupScreen from "./SetupScreen.vue"
import { connectModel, justConnected, setup, stepsOpen } from "@/state/setup/state"
import { useTabsStore } from "@/state/tabs/tabs"
import { useLocaleStore } from "@/platform/i18n/locale"
import { loadLocale } from "@/platform/i18n/locales"

beforeAll(() => Promise.all(["ja", "de"].map(loadLocale)))
// jsdom scrolls nothing.
Element.prototype.scrollIntoView = () => {}

const at = (screen, name) => screen.find(`[data-test="${name}"]`)
const done = { type: "done", model: "m/x", creature: "", text: said("Connected to x") }
const problem = (id, actions, extra = {}) => ({
  type: "problem",
  problem: { id, title: said(id), cause: said("why"), detail: "", actions, ...extra },
})
const action = (id, extra = {}) => ({ id, label: id, ...extra })

async function open(view = ownerView(), props = {}) {
  setup.view = null
  api.view.mockResolvedValue(view)
  api.detect.mockResolvedValue(view)
  const screen = mount(SetupScreen, {
    props,
    attachTo: document.body,
    global: { stubs: { DirectoryPicker: true } },
  })
  await flushPromises()
  return screen
}
async function click(screen, name) {
  await at(screen, name).trigger("click")
  await flushPromises()
}
async function type(screen, kind, value) {
  const field = at(screen, `setup-value-${kind}`)
  await field.setValue(value)
  field.element.closest("form").dispatchEvent(new Event("submit", { cancelable: true }))
  await flushPromises()
}
/** Send a key in the field that takes one of any company. */
async function paste(screen, key) {
  await at(screen, "setup-paste-key").setValue(key)
  await at(screen, "setup-source-key").find("form").trigger("submit")
  await flushPromises()
}
const connected = (extra = {}) =>
  api.view.mockResolvedValue(ownerView({ connected: true, needed: false, model: "m/x", ...extra }))

beforeEach(() => {
  setActivePinia(createPinia())
  document.body.innerHTML = ""
  wire.requests.length = wire.signals.length = wire.scripts.length = wire.followed.length = 0
  stepsOpen.value = false
  justConnected.value = ""
  vi.clearAllMocks()
  localStorage.clear()
})

describe("SetupScreen", () => {
  it("goes from a key to the start page, asking once whether creatures ask", async () => {
    const screen = await open()
    wire.scripts.push([
      { type: "check", check: "credentials", state: "ok", text: said("Login read") },
      { type: "notice", text: said("one short request") },
      done,
    ])
    connected()
    await paste(screen, " sk-1 ")
    expect(wire.requests).toEqual([{ kind: "key", key: "sk-1" }])
    expect(at(screen, "setup-connected").text()).toBe("Connected to x")

    api.approvals.mockResolvedValue({ ...ownerView().approvals, answered: true, chosen: "free" })
    await click(screen, "setup-approvals-free")
    expect(api.approvals).toHaveBeenCalledWith("free")
    expect([stepsOpen.value, justConnected.value]).toEqual([false, ""])
    expect(accept.mock.calls).toEqual([["approvals.off"]])
  })

  it("asks somebody new first what they want, and leads to a Gems without the other questions", async () => {
    lessons.get.mockResolvedValue({ data: { new: true, way: "", seen: [] } })
    kept.of = ""
    const way = {
      title: said("What first?"),
      options: ["creature", "gem"].map((id) => ({ id, title: said(id), detail: said("") })),
    }
    const screen = await open(ownerView({ way }))
    expect(at(screen, "setup-source-key").exists()).toBe(false)
    lessons.post.mockResolvedValue({ data: {} })
    await click(screen, "setup-way-gem")
    expect(lessons.post).toHaveBeenCalledWith("/lessons/way", { way: "gem" })
    expect(at(screen, "setup-way-back").exists()).toBe(true)
    wire.scripts.push([done])
    connected({ way })
    await paste(screen, "sk-1")
    expect(at(screen, "setup-approvals").exists()).toBe(false)
    Object.assign(kept, { isNew: false, way: "" })
    lessons.get.mockResolvedValue({ data: { new: false, way: "", seen: [] } })
  })

  it("shows the request it is about to send while the answer is awaited", async () => {
    const screen = await open(ownerView({ found: [source("env", { provider: "openai" })] }))
    let finish
    wire.scripts.push([
      { type: "notice", text: said("one short request") },
      new Promise((resolve) => (finish = resolve)),
    ])
    await screen.find('[data-test="setup-source-env"] button').trigger("click")
    await flushPromises()
    expect(at(screen, "setup-notice").text()).toBe("one short request")
    expect(at(screen, "setup-cancel").exists()).toBe(true)
    await click(screen, "setup-cancel")
    expect(wire.signals[0].aborted).toBe(true)
    expect(at(screen, "setup-sources").exists()).toBe(true)
    finish(done)
    await flushPromises()
    expect(at(screen, "setup-sources").exists()).toBe(true)
  })

  it("offers the ways out of a problem and goes on with the changed answer", async () => {
    const screen = await open()
    await screen.find('[data-test="setup-source-address"] button').trigger("click")
    wire.scripts.push(
      [problem("server_down", [action("retry"), action("edit_address"), action("other_way")])],
      [
        problem("key_ambiguous", [
          action("choose_provider", { providers: [{ id: "openai", name: "OpenAI" }] }),
        ]),
      ],
      [{ type: "models", models: ["a", "b"], title: said("Which?") }],
      [problem("model_unavailable", [action("choose_model"), action("other_way")])],
      [problem("no_answer", [action("choose_model", { models: ["c"] })])],
      [problem("x", [action("other_way")])],
    )
    await at(screen, "setup-value-api").setValue("anthropic")
    await at(screen, "setup-value-key").setValue(" k1 ")
    await type(screen, "address", "http://a/v1")
    await click(screen, "setup-act-edit_address")
    const kept = ["address", "api", "key"].map((n) => at(screen, `setup-value-${n}`).element.value)
    expect(kept).toEqual(["http://a/v1", "anthropic", "k1"])
    expect(at(screen, "setup-act-retry").classes()).not.toContain("bg-iolite")
    await type(screen, "address", "http://b/v1")
    await click(screen, "setup-act-choose_provider")
    await click(screen, "setup-pick-openai")
    await click(screen, "setup-pick-b")
    await click(screen, "setup-act-choose_model")
    await type(screen, "model", "typed")
    await click(screen, "setup-act-choose_model")
    await click(screen, "setup-pick-c")
    expect(wire.requests.at(-1)).toMatchObject({
      kind: "server",
      provider: "openai",
      base_url: "http://b/v1",
      api: "anthropic",
      key: "k1",
      model: "c",
    })
    expect(wire.requests.map((r) => r.model)).toEqual([
      undefined,
      undefined,
      undefined,
      "b",
      "typed",
      "c",
    ])
    await click(screen, "setup-act-other_way")
    expect(at(screen, "setup-sources").exists()).toBe(true)
  })

  it("shows a code with its page, takes a pasted one, and can go without the way back", async () => {
    const pages = [{ id: "openrouter", name: "OpenRouter", url: "https://or/keys" }]
    const screen = await open(
      ownerView({ other: [source("openrouter"), source("key", { pages })] }),
    )
    await click(screen, "company-openrouter")
    const never = new Promise(() => {})
    const signIn = (extra) => ({
      type: "sign_in",
      url: "https://x/auth",
      text: said("t"),
      ...extra,
    })
    wire.scripts.push([signIn({ paste: false }), never], [signIn({ paste: true }), never])
    await screen.find('[data-test="setup-source-openrouter"] button').trigger("click")
    await flushPromises()
    expect(wire.requests[0].same_computer).toBe(true)
    await click(screen, "setup-by-code")
    expect(wire.requests[1].same_computer).toBe(false)
    await type(screen, "code", "abc")
    expect(api.code).toHaveBeenCalledWith("a1", "abc")
  })

  it("takes the address of a page that did not open, and goes on with the sign-in it has", async () => {
    const screen = await open(ownerView({ other: [source("codex")] }))
    const never = new Promise(() => {})
    const page = { type: "sign_in", url: "https://x/auth", field: "address", text: said("t") }
    const back = { paste_text: said("Copy the address") }
    const wayOut = action("by_browser", { set: { way: "paste" } })
    const again = action("retry", { set: { signed_in: true } })
    wire.scripts.push(
      [{ ...page, ...back, paste: false, returns: true }, never],
      [problem("sign_in_failed", [wayOut])],
      [{ ...page, ...back, paste: true, returns: false }, problem("no_answer", [again])],
      [problem("model_unavailable", [action("choose_model", { models: [] })])],
    )
    await screen.find('[data-test="setup-source-codex"] button').trigger("click")
    await flushPromises()
    expect(at(screen, "setup-value-returned").exists()).toBe(false)
    await click(screen, "setup-stuck")
    api.code.mockRejectedValueOnce(new Error("another page"))
    await type(screen, "returned", "https://x/auth")
    expect(at(screen, "setup-error").text()).toBe("another page")
    await type(screen, "returned", "http://127.0.0.1/?code=1")
    expect(at(screen, "setup-error").exists()).toBe(false)
    await click(screen, "setup-by-code")
    await click(screen, "setup-act-by_browser")
    expect(wire.requests.at(-1)).toMatchObject({ kind: "codex", way: "paste" })
    await click(screen, "setup-act-retry")
    expect(wire.requests.at(-1)).toMatchObject({ way: "paste", signed_in: true })
    // A list without a model is no way on: the name can be typed.
    await click(screen, "setup-act-choose_model")
    expect(at(screen, "setup-value-model").exists()).toBe(true)
  })

  it("keeps the search of the present language when an earlier one ends after it", async () => {
    const answers = []
    const screen = await open()
    api.detect.mockImplementation(() => new Promise((resolve) => answers.push(resolve)))
    for (const lang of ["ja", "de"]) {
      useLocaleStore().locale = lang
      await flushPromises()
    }
    expect(answers).toHaveLength(2)
    const found = (title) => ownerView({ found: [source("env", { title: said(title) })] })
    answers[1](found("Schlüssel"))
    answers[0](found("キー"))
    await flushPromises()
    expect(at(screen, "setup-source-env").text()).toContain("Schlüssel")
  })

  it("does not offer what cannot be used yet, and says what a program needs first", async () => {
    const command = "x login"
    const signedOut = source("program", { id: "p", usable: false, here: true, command })
    const screen = await open(
      ownerView({ other: [source("grok"), signedOut, source("server", { models: [] })] }),
    )
    await screen.find('[data-test="setup-source-p"] button').trigger("click")
    expect(wire.requests).toEqual([])
    expect(at(screen, "setup-program-steps").text()).toContain("x login")
    expect(at(screen, "setup-install").exists()).toBe(false)
    await click(screen, "setup-look")
    expect(api.detect).toHaveBeenCalledTimes(2)
    for (const id of ["grok", "server"])
      expect(screen.find(`[data-test="setup-source-${id}"] button`).element.disabled, id).toBe(true)
  })

  it("ends on the start page, which says what was connected", async () => {
    const screen = await open(ownerView({ found: [source("program", { id: "p", usable: true })] }))
    connected({ model: "", approvals: { ...ownerView().approvals, answered: true } })
    wire.scripts.push([{ ...done, creature: "@kt-x/creatures/x" }])
    await screen.find('[data-test="setup-source-p"] button').trigger("click")
    await flushPromises()
    expect([stepsOpen.value, justConnected.value]).toEqual([false, "Connected to x"])
  })

  it("stays with what else was asked for, and leaves it to KT when the user has enough", async () => {
    const rows = [install("agy", "installing", { done: 5, total: 10 }), install("claude", "ready")]
    const screen = await open(ownerView({ installs: rows }))
    connected({ installs: rows })
    wire.scripts.push([done], [done])
    await paste(screen, "sk-1")
    expect(at(screen, "setup-connected").exists()).toBe(true)
    expect(at(screen, "install-agy").attributes("data-state")).toBe("installing")
    await click(screen, "install-next-claude")
    expect(wire.requests.at(-1)).toMatchObject({ kind: "program", provider: "claude" })
    api.stopInstall.mockResolvedValue({ installs: [rows[1]] })
    await click(screen, "install-stop-agy")
    expect(at(screen, "install-agy").exists()).toBe(false)
    await click(screen, "setup-more")
    expect(at(screen, "setup-sources").exists()).toBe(true)
    screen.unmount()

    const other = await open(ownerView({ installs: rows }))
    connected({ installs: rows })
    wire.scripts.push([done])
    await paste(other, "sk-1")
    await click(other, "setup-finish")
    const approvals = { ...ownerView().approvals, answered: true }
    api.approvals.mockResolvedValue(approvals)
    connected({ installs: rows, approvals })
    await click(other, "setup-later")
    expect(api.approvals).toHaveBeenLastCalledWith("later")
    expect(stepsOpen.value).toBe(false)
  })

  it("offers other ways in the first steps without the one that is connected now", async () => {
    const program = (provider) => source("program", { id: provider, provider, usable: true })
    const rows = [install("kt-biome", "ready")]
    const found = [program("claude-code"), program("agy")]
    const screen = await open(ownerView({ installs: rows, found }))
    connected({ installs: rows, found })
    wire.scripts.push([done])
    await screen.find('[data-test="setup-source-claude-code"] button').trigger("click")
    await flushPromises()
    await click(screen, "setup-more")
    expect(at(screen, "setup-source-claude-code").exists()).toBe(false)
    expect(at(screen, "setup-source-agy").exists()).toBe(true)
  })

  it("knows a server that was found when its address was typed", async () => {
    const rows = [install("kt-biome", "ready")]
    const found = [source("server", { provider: "vllm", base_url: "http://a/v1", models: ["m"] })]
    const screen = await open(ownerView({ installs: rows, found }))
    connected({ installs: rows, found })
    wire.scripts.push([done])
    await screen.find('[data-control="setup.way:address"]').trigger("click")
    await type(screen, "address", "http://a/v1")
    await click(screen, "setup-more")
    expect(at(screen, "setup-source-address").exists()).toBe(true)
    expect(at(screen, "setup-source-server").exists()).toBe(false)
  })

  it("comes back to a sign-in that runs, also when the line is cut", async () => {
    vi.useFakeTimers({ toFake: ["setTimeout"] })
    const page = { type: "sign_in", url: "https://x/auth", text: said("t"), paste: false }
    const there = { id: "a7", request: { kind: "codex", provider: "", key: "" } }
    wire.scripts.push(
      [{ type: "attempt", attempt: "a7" }, page],
      [{ type: "attempt", attempt: "a7" }, page, problem("no_answer", [action("retry")])],
    )
    const screen = await open(ownerView({ attempt: there }))
    expect(at(screen, "setup-open-page").exists()).toBe(true)
    await vi.runAllTimersAsync()
    await flushPromises()
    vi.useRealTimers()
    expect(wire.followed).toHaveLength(2)
    await click(screen, "setup-act-retry")
    expect(wire.requests).toEqual([expect.objectContaining({ kind: "codex", after: "a7" })])
    // Put away here, it is put away at the host.
    await click(screen, "setup-cancel")
    expect(api.endAttempt).toHaveBeenLastCalledWith("a1")
  })

  it("lists every way first, then what else there is, and leads from a phone to the KT of a computer", async () => {
    const away = { elsewhere: true, how: "Start KT there", button: "Connect" }
    const found = [source("server", { models: ["a"] })]
    const other = [
      source("codex"),
      source("program", { id: "program:claude-code", command: "claude auth login", ...away }),
      source("key", { pages: [{ id: "deepseek", name: "DeepSeek", url: "https://ds/keys" }] }),
      source("address"),
    ]
    const screen = await open(ownerView({ found, other, starter: offer("kt-biome") }))
    const parts = ["source-", "starter", "programs", "demo"].map(
      (one) => `[data-test^="setup-${one}"]`,
    )
    const order = screen.findAll(parts.join()).map((part) => part.attributes("data-test"))
    expect(order).toEqual([
      "setup-source-server",
      "setup-source-codex",
      "setup-source-program:claude-code",
      "setup-source-key",
      "setup-source-address",
      "setup-starter",
      "setup-programs",
      "setup-demo",
    ])
    await screen.find('[data-test="setup-source-program:claude-code"] button').trigger("click")
    const pages = []
    const listen = (event) => pages.push(event.detail.page)
    window.addEventListener("kt-open-host-picker", listen)
    await click(screen, "setup-elsewhere")
    window.removeEventListener("kt-open-host-picker", listen)
    expect(pages).toEqual(["add"])
    expect(wire.requests).toEqual([])
  })

  it("installs kt-biome in a row from the press on, and offers it no more once it is here", async () => {
    const [starter, id] = [offer("kt-biome"), "kt-biome"]
    const rows = (state, extra) => ({ installs: [install(id, state, extra)], starter })
    const screen = await open(ownerView({ starter }))
    const { problem: failed } = problem("package_install", [action("retry")])
    api.install.mockResolvedValueOnce(rows("failed", { problem: failed }))
    await click(screen, "offer-take-kt-biome")
    expect(at(screen, "setup-starter").exists()).toBe(false)
    const here = { installs: [], starter: offer(id, { state: "installed" }) }
    api.install.mockResolvedValueOnce(here)
    await click(screen, "install-again-kt-biome")
    expect(at(screen, "offer-look-kt-biome").exists()).toBe(true)
    expect(at(screen, "offer-take-kt-biome").exists()).toBe(false)
    expect(at(screen, "setup-sources").exists()).toBe(true)
  })

  it("plays the demo without a model", async () => {
    const screen = await open()
    for (const way of ["setup-demo", "setup-no-account"]) {
      sessions.lessons.mockClear()
      await click(screen, way)
      expect(sessions.lessons.mock.calls, way).toEqual([[{ demo: true }]])
    }
  })

  it("sends a key to the company whose name was pressed", async () => {
    const pages = ["moonshot", "deepseek"].map((id) => ({
      id,
      name: id,
      url: `https://${id}/keys`,
    }))
    const screen = await open(ownerView({ other: [source("key", { pages })] }))
    await click(screen, "company-moonshot")
    wire.scripts.push([done])
    connected()
    await type(screen, "key", " k1 ")
    expect(wire.requests).toEqual([{ kind: "key", key: "k1", provider: "moonshot" }])
  })

  it("offers the lessons in the first steps only, and to who has not been through them", async () => {
    const connectedOnce = { connected: true, needed: false, fresh: false }
    for (const [view, props] of [
      [{ lessons_over: true }, {}],
      [connectedOnce, { again: true }],
    ])
      expect(at(await open(ownerView(view), props), "setup-demo").exists()).toBe(false)
  })

  it("goes back to the tab that asked for a model once the questions are answered", async () => {
    const openTab = vi.spyOn(useTabsStore(), "openTab").mockImplementation(() => {})
    const gem = { kind: "gem", id: "gem" }
    connectModel({ from: gem })
    openTab.mockClear()
    const screen = await open(ownerView(), { again: true })
    connected()
    wire.scripts.push([done])
    await paste(screen, "sk-1")
    expect(openTab).not.toHaveBeenCalled()
    api.approvals.mockResolvedValue({ ...ownerView().approvals, answered: true, chosen: "ask" })
    await click(screen, "setup-approvals-ask")
    expect(openTab.mock.calls).toEqual([[gem]])
  })

  it("tells a guest who has to act and shows no way to enter a key", async () => {
    const texts = { title: said("Not finished"), detail: said("Ask them") }
    const guest = (reason) => ({ audience: "guest", reason, needed: true, texts })
    const screen = await open(guest("not_ready"))
    expect(screen.text()).toContain("Ask them")
    expect(screen.find("input").exists()).toBe(false)
    expect(at(screen, "setup-enter").exists()).toBe(false)
    expect(api.detect).not.toHaveBeenCalled()
    expect(at(await open(guest("admin_token")), "setup-enter").exists()).toBe(true)
  })
})
