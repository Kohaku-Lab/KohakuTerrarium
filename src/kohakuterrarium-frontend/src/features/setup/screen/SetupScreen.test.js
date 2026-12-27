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
  take: vi.fn(),
  endAttempt: vi.fn(async () => {}),
  installs: vi.fn(),
  stopInstall: vi.fn(),
}))
const wire = vi.hoisted(() => ({ requests: [], scripts: [], signals: [], followed: [] }))
const sessions = vi.hoisted(() => ({
  begin: vi.fn(async () => ({ configPath: "@/creatures/x", begin: { practice: "/p" } })),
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
vi.mock("@/features/newSession/NewSession.vue", () => ({
  default: {
    props: ["initialConfig"],
    template: "<div data-test='window'>{{ initialConfig }}</div>",
  },
}))
const accept = vi.hoisted(() => vi.fn(async () => {}))
vi.mock("@/state/audit/audit", () => ({ useAuditStore: () => ({ accept }) }))
vi.mock("@/features/setup/sessions", () => ({
  beginWith: sessions.begin,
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
import ConnectPart from "@/features/setup/settings/ConnectPart.vue"
import { connectModel, connecting, justConnected, setup, stepsOpen } from "@/state/setup/state"
import { useTabsStore } from "@/state/tabs/tabs"
import { useLocaleStore } from "@/platform/i18n/locale"
import { loadLocale } from "@/platform/i18n/locales"

beforeAll(() => Promise.all(["ja", "de"].map(loadLocale)))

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
  await at(screen, `setup-value-${kind}`).setValue(value)
  await screen.find("form").trigger("submit")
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
    await screen.find('[data-test="setup-source-key"] button').trigger("click")
    wire.scripts.push([
      { type: "check", check: "credentials", state: "ok", text: said("Login read") },
      { type: "notice", text: said("one short request") },
      done,
    ])
    connected()
    await type(screen, "key", " sk-1 ")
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
    await screen.find('[data-test="setup-source-key"] button').trigger("click")
    await type(screen, "key", "sk-1")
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
    const screen = await open(ownerView({ other: [source("openrouter")] }))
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
    answers[1](ownerView({ other: [source("key", { title: said("Schlüssel") })] }))
    answers[0](ownerView({ other: [source("key", { title: said("キー") })] }))
    await flushPromises()
    expect(at(screen, "setup-source-key").text()).toContain("Schlüssel")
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
    await screen.find('[data-test="setup-source-key"] button').trigger("click")
    connected({ installs: rows })
    wire.scripts.push([done], [done])
    await type(screen, "key", "sk-1")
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
    await other.find('[data-test="setup-source-key"] button').trigger("click")
    await type(other, "key", "sk-1")
    await click(other, "setup-finish")
    const approvals = { ...ownerView().approvals, answered: true }
    api.approvals.mockResolvedValue(approvals)
    connected({ installs: rows, approvals })
    await click(other, "setup-later")
    expect(api.approvals).toHaveBeenLastCalledWith("later")
    expect(stepsOpen.value).toBe(false)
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

  it("offers the demo before the other ways, under what was found here", async () => {
    const found = [source("server", { models: ["a"] })]
    const other = [source("key")]
    const screen = await open(ownerView({ found, other }))
    const order = screen
      .findAll('[data-test^="setup-source-"], [data-test="setup-demo"]')
      .map((part) => part.attributes("data-test"))
    expect(order).toEqual(["setup-source-server", "setup-demo", "setup-source-key"])
  })

  it("puts the subscriptions first and leads from a phone to the KT of a computer", async () => {
    const away = {
      part: "subscriptions",
      elsewhere: true,
      how: "Start KT there",
      button: "Connect",
    }
    const other = [
      source("codex", { part: "subscriptions" }),
      source("program", { id: "program:claude-code", command: "claude auth login", ...away }),
      source("key", { part: "other" }),
    ]
    const screen = await open(ownerView({ other }))
    const order = screen
      .findAll('[data-test^="setup-source-"], [data-test="setup-demo"]')
      .map((part) => part.attributes("data-test"))
    expect(order).toEqual([
      "setup-source-codex",
      "setup-source-program:claude-code",
      "setup-demo",
      "setup-source-key",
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

  it("offers kt-biome without a model, and says when it could not be fetched", async () => {
    const screen = await open(ownerView({ starter: offer("kt-biome") }))
    const failed = problem("package_install", [action("retry"), action("other_way")]).problem
    api.take.mockResolvedValueOnce({ offer: null, problem: failed })
    await click(screen, "offer-take-kt-biome")
    expect(at(screen, "setup-act-other_way").exists()).toBe(false)
    const installed = offer("kt-biome", { state: "installed" })
    api.take.mockResolvedValueOnce({ offer: installed, problem: null })
    await click(screen, "setup-act-retry")
    expect(at(screen, "offer-state-kt-biome").text()).toContain("kt-biome is here")
    expect(at(screen, "offer-take-kt-biome").exists()).toBe(false)
    expect(at(screen, "setup-sources").exists()).toBe(true)
  })

  it("plays the demo without a model", async () => {
    const screen = await open()
    await click(screen, "setup-demo")
    expect(sessions.lessons).toHaveBeenLastCalledWith({ demo: true })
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
    await screen.find('[data-test="setup-source-key"] button').trigger("click")
    connected()
    wire.scripts.push([done])
    await type(screen, "key", "sk-1")
    expect(openTab).not.toHaveBeenCalled()
    api.approvals.mockResolvedValue({ ...ownerView().approvals, answered: true, chosen: "ask" })
    await click(screen, "setup-approvals-ask")
    expect(openTab.mock.calls).toEqual([[gem]])
  })

  it("has one Back in Settings, which leaves an attempt first and then the ways", async () => {
    const found = [source("env", { provider: "openai" })]
    const view = ownerView({ needed: false, fresh: false, connected: true, model: "m/x", found })
    setup.view = null
    api.view.mockResolvedValue(view)
    api.detect.mockResolvedValue(view)
    connecting.value = true
    const section = mount(ConnectPart, { global: { stubs: { DirectoryPicker: true } } })
    await flushPromises()
    wire.scripts.push([problem("refused", [action("retry")])])
    await section.find('[data-test="setup-source-env"] button').trigger("click")
    await flushPromises()
    expect(at(section, "setup-attempt").exists()).toBe(true)
    expect(at(section, "setup-cancel").exists()).toBe(false)
    await click(section, "setup-section-back")
    expect(at(section, "setup-sources").exists()).toBe(true)
    await click(section, "setup-section-back")
    expect(connecting.value).toBe(false)
    section.unmount()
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

  it("says when the host did not carry out a step, and lets it be tried again", async () => {
    connecting.value = true
    const answered = { ...ownerView().approvals, answered: true }
    const screen = await open(ownerView(), { again: true })
    connected({ approvals: answered })
    wire.scripts.push([done])
    await screen.find('[data-test="setup-source-key"] button').trigger("click")
    await type(screen, "key", "sk-1")
    sessions.begin.mockRejectedValueOnce(new Error("no package"))
    await click(screen, "setup-begin")
    expect(at(screen, "setup-failed").text()).toBe("no package")
    await click(screen, "setup-begin")
    expect(at(screen, "window").text()).toBe("@/creatures/x")
    connecting.value = false
  })
})
