/** Settings → Providers against a server of the test: what is there, what it lacks, and what can be added. */

import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import ElementPlus, { ElMessage, ElMessageBox } from "element-plus"
import { defineComponent, h } from "vue"

import { addressSource, ownerView, said, source } from "@/features/setup/testing"

const server = vi.hoisted(() => ({}))
vi.mock("@/platform/api/api", () => ({
  settingsAPI: {
    getBackends: async () => {
      await server.reading
      return { backends: server.backends.map((one) => ({ ...one })) }
    },
    getKeys: async () => ({
      providers: server.backends.map(({ name, built_in, has_token, available }) => ({
        provider: name,
        built_in,
        has_key: Boolean(has_token),
        available: Boolean(available || has_token),
        masked_key: has_token ? "sk-…1234" : "",
      })),
    }),
    saveKey: (...args) => server.saveKey(...args),
    removeKey: async (name) => void (server.named(name).has_token = false),
    saveBackend: async (body) => void server.saved.push(body),
    deleteBackend: async (name) => {
      server.backends = server.backends.filter((one) => one.name !== name)
      return {}
    },
    lookAtBackend: (name) => server.look(name),
    getNativeTools: async () => ({ tools: [] }),
    getCodexUsage: (node) => server.codex(node),
    getPlanUsage: (name, node) => server.plan(name, node),
    getGrokUsage: (node) => server.grok(node),
    getGrokStatus: (node) => server.grokStatus(node),
    codexResetConsume: (...args) => server.redeem(...args),
    useResetCard: (...args) => server.useCard(...args),
  },
  configAPI: { getModels: async () => [] },
  default: { get: async () => ({}) },
}))
vi.mock("@/state/setup/setupApi", () => ({
  setupAPI: {
    view: async () => server.view(),
    detect: async () => server.view(),
    installs: async () => ({ installs: [] }),
    endAttempt: async () => {},
  },
  followEvents: async function* () {},
  connectEvents: async function* (request) {
    server.asked.push(request)
    yield* server.events
  },
}))
vi.mock("@/state/connect/programsApi", () => ({
  programsAPI: { list: async () => server.programs.map((one) => ({ ...one })) },
}))
vi.mock("@/platform/i18n/i18n", async (original) => ({
  ...(await original()),
  useI18n: () => ({
    locale: { value: "en" },
    t: (key, params = {}) => [key, ...Object.values(params)].join(" "),
  }),
}))

import ProviderEntry from "./ProviderEntry.vue"
import ProvidersSection from "./ProvidersSection.vue"
import { useProviders } from "./useProviders"
import { askedAnchor } from "@/state/settings/settingsNav"
import { connecting, setup } from "@/state/setup/state"

const known = (name, more = {}) => ({
  name,
  backend_type: "openai",
  built_in: true,
  source: "builtin",
  base_url: "",
  outage: { enabled: true, tries: 20, first_wait: 30 },
  ...more,
})
const own = (name, more = {}) =>
  known(name, { built_in: false, source: "user", base_url: "https://a.test/v1", ...more })
const page = (id, more = {}) => ({
  id,
  name: `${id} company`,
  url: `https://${id}.test/keys`,
  ...more,
})
const NOW = Date.now() / 1000
const windowOf = (minutes, used) => ({
  used_percent: used,
  window_minutes: minutes,
  resets_at: NOW + 60,
})
const codexUsage = (more = {}) => ({
  status: "ok",
  source: "live",
  captured_at: NOW,
  snapshots: [{ limit_id: "codex", plan_type: "plus", primary: windowOf(300, 10), credits: null }],
  reset_credits: { credits: [{ id: "one", title: "A reset" }] },
  ...more,
})
const grokUsage = (more = {}) => ({
  status: "ok",
  source: "live",
  captured_at: NOW,
  window: { period: "weekly", used_percent: 1, resets_at: NOW + 60 },
  products: [],
  prepaid_balance: 0,
  ...more,
})

let shown
let providers
async function open() {
  const Page = defineComponent(() => {
    providers = useProviders()
    providers.load()
    return () => h(ProvidersSection, { providers, title: "Providers" })
  })
  shown = mount(Page, {
    attachTo: document.body,
    global: { plugins: [ElementPlus], stubs: { NodeScope: true, SettingsFold: true } },
  })
  await flushPromises()
  await flushPromises()
}
const row = (name) => shown.find(`[data-provider-state][data-place="provider:${name}"]`)
const stateOf = (name) => row(name).attributes("data-provider-state")
const test = (name) => shown.find(`[data-test="${name}"]`)
const rows = () =>
  shown
    .findAll("[data-provider-state]")
    .map((one) => one.attributes("data-place").slice("provider:".length))
async function press(found) {
  await found.trigger("click")
  await flushPromises()
}
/** Press `id` in the menu of the row `name`. */
async function choose(name, id) {
  const entry = shown.findAllComponents(ProviderEntry).find((one) => one.props("id") === name)
  const item = entry.props("items").find((one) => one?.id === id)
  item.run()
  await flushPromises()
}

beforeEach(() => {
  setActivePinia(createPinia())
  Object.assign(setup, { view: null, failed: false })
  connecting.value = false
  askedAnchor.value = ""
  Element.prototype.scrollIntoView = vi.fn()
  for (const kind of ["success", "error", "info", "warning"])
    vi.spyOn(ElMessage, kind).mockImplementation(() => {})
  Object.assign(server, {
    backends: [
      known("codex", { backend_type: "codex", available: true }),
      known("deepseek", { has_token: true }),
      known("openai"),
      known("gemini"),
    ],
    pages: [page("openai"), page("deepseek"), page("gemini"), page("kimi-code", { plan: true })],
    asked: [],
    events: [],
    saved: [],
    reading: null,
    named: (name) => server.backends.find((one) => one.name === name),
    view: () =>
      ownerView({
        connected: true,
        approvals: { answered: true },
        other: [
          source("codex", { provider: "codex", provider_name: "ChatGPT" }),
          source("key", { pages: server.pages }),
          addressSource(),
        ],
      }),
    saveKey: async (name) => void (server.named(name).has_token = true),
    look: async () => null,
    codex: async () => codexUsage(),
    programs: [],
    plan: async () => ({ status: "no_data", windows: [] }),
    grok: async () => grokUsage(),
    grokStatus: async () => ({ authenticated: true, source: "grok-cli" }),
    redeem: async () => ({ outcome: "reset" }),
  })
})
afterEach(() => {
  shown?.unmount()
  vi.restoreAllMocks()
})

describe("what is there", () => {
  it("shows each provider once, and those without a key among what can be added", async () => {
    server.backends.push(
      known("grok-subscription", { backend_type: "grok-subscription" }),
      own("my-proxy", { backend_type: "codex" }),
      own("echo", {
        source: "package",
        package: "pkg-x",
        credentials: "external",
        available: true,
      }),
    )
    await open()
    expect(rows()).toEqual(["codex", "deepseek", "my-proxy", "echo"])
    // A proxy with an address of its own takes a key, whatever API it speaks.
    expect(row("my-proxy").find('[data-control="key.edit:my-proxy"]').exists()).toBe(true)
    expect(row("echo").text()).toContain("pkg-x")
    expect(test("company-openai").exists() && test("company-gemini").exists()).toBe(true)
    expect(test("company-deepseek").exists()).toBe(false)
    expect(shown.find('[data-control="setup.way:codex"]').exists()).toBe(false)
  })

  it("shows how much of ChatGPT is used by the length of each window", async () => {
    server.codex = async () =>
      codexUsage({
        snapshots: [
          {
            limit_id: "codex",
            plan_type: "pro",
            primary: windowOf(299, 40),
            secondary: windowOf(10080, 96),
          },
        ],
      })
    await open()
    const said = row("codex").text()
    expect(said).toContain("providers.window.hours 5")
    expect(said).toContain("providers.window.days 7")
    expect(row("codex").find("[data-credits]").exists()).toBe(false)
    const tones = row("codex").findAll("[data-usage-bar]")
    expect(tones.map((bar) => bar.attributes("data-tone"))).toEqual(["purple", "coral"])
  })

  it("shows what the answers of a package told, with their age, for each machine", async () => {
    const fromPackage = { source: "package", package: "pkg", credentials: "external" }
    const tells = { ...fromPackage, available: true, plan_windows: true }
    server.backends.push(
      own("claude-code", tells),
      own("agy", { ...tells, plan_windows: false }),
      own("echo", tells),
    )
    server.programs = ["claude-code", "agy"].map((id) => ({ id, here: true, usable: true }))
    const asked = []
    server.plan = async (name, node) => {
      asked.push(`${name} ${node}`)
      if (name !== "claude-code" || node !== "_host") return { status: "no_data", windows: [] }
      const told = { name: "", minutes: 300, used_percent: 41, resets_at: NOW + 60 }
      const windows = [told, { ...told, name: "Opus", minutes: 10080, used_percent: 96 }]
      const measured_at = NOW - 60
      return {
        status: "ok",
        captured_at: measured_at,
        windows: windows.map((one) => ({ ...one, measured_at })),
      }
    }
    await open()
    const claude = row("claude-code")
    expect(claude.text()).toContain("providers.window.hours 5")
    expect(claude.text()).toContain("Opus · providers.window.days 7")
    expect(claude.findAll("[data-usage-bar]").map((bar) => bar.attributes("data-tone"))).toEqual([
      "purple",
      "coral",
    ])
    expect(claude.get("[data-measured]").text()).toContain("providers.usage.asOf")
    // Of one that told nothing yet the row is as it is without figures.
    expect(row("echo").find('[data-place="usage"]').exists()).toBe(false)
    expect(asked.sort()).toEqual(["claude-code _host", "echo _host"])

    providers.lookAt("worker")
    await flushPromises()
    expect(asked).toContain("claude-code worker")
    expect(row("claude-code").find("[data-usage-bar]").exists()).toBe(false)

    providers.lookAt("_host")
    await flushPromises()
    expect(row("claude-code").find("[data-usage-bar]").exists()).toBe(true)
    // Somebody else signs in to the program: the figures are not theirs.
    server.plan = async () => ({ status: "no_data", windows: [] })
    await providers.loadPrograms()
    await flushPromises()
    expect(row("claude-code").find("[data-usage-bar]").exists()).toBe(false)
  })

  it("asks to sign in again in the row when a login has ended", async () => {
    server.codex = async () => ({ status: "auth_expired", snapshots: [] })
    await open()
    expect(stateOf("codex")).toBe("ended")
    expect(row("codex").find('[data-control="subscription.sign-in:codex"]').exists()).toBe(true)
    expect(row("codex").find("[data-usage-bar]").exists()).toBe(false)
  })

  it.each([
    ["the Grok CLI renews its own", "grok-cli", "ready"],
    ["that of OpenCode has to be made again", "opencode", "ended"],
  ])("a Grok login whose time is over: %s", async (_how, from, state) => {
    server.backends.push(
      known("grok-subscription", { backend_type: "grok-subscription", available: true }),
    )
    server.grokStatus = async () => ({ authenticated: true, source: from, expires_at: NOW - 60 })
    await open()
    expect(stateOf("grok-subscription")).toBe(state)
  })

  const http = (status) => () =>
    Promise.reject({ response: { status, data: { detail: "a token sk-secret" } } })
  // What a refresh ends with, and whether the figures before stay.
  const LOST = [
    ["the service fails", http(500), true],
    ["nothing answers", () => Promise.reject(new Error("timeout")), true],
    ["it cannot be told now", async () => ({ status: "unavailable" }), true],
    ["the account may not", http(403), false],
    ["the machine is not there", http(404), false],
    ["there is none", async () => ({ status: "no_data" }), false],
  ]
  it.each(
    [
      ["codex", "codex"],
      ["grok-subscription", "grok"],
    ].flatMap((one) => LOST.map((lost) => [...one, ...lost])),
  )("%s (%s), figures of before when %s", async (name, api, _how, answer, stay) => {
    server.backends.push(
      known("grok-subscription", { backend_type: "grok-subscription", available: true }),
    )
    await open()
    server[api] = answer
    await choose(name, "refresh")
    const part = row(name)
    expect([part.find("[data-usage-bar]").exists(), part.find("[data-stale]").exists()]).toEqual([
      stay,
      stay,
    ])
    expect(shown.text()).not.toContain("sk-secret")
  })

  it("shows nothing of the machine before, also when that one answers late", async () => {
    const late = Promise.withResolvers()
    server.codex = (node) => (node === "_host" ? late.promise : codexUsage({ snapshots: [] }))
    await open()
    providers.lookAt("worker")
    await flushPromises()
    late.resolve(codexUsage({ promo_message: "of the host" }))
    await flushPromises()
    expect(row("codex").text()).not.toContain("of the host")
  })

  it("redeems a reset once, on its machine", async () => {
    const answer = Promise.withResolvers()
    const asked = []
    server.redeem = (body, node) => {
      asked.push([body.creditId, node])
      return answer.promise
    }
    await open()
    await press(row("codex").get("[data-reset-redeem]"))
    await press(row("codex").get("[data-reset-redeem]"))
    providers.lookAt("worker")
    await flushPromises()
    answer.resolve({ outcome: "reset" })
    await flushPromises()
    expect(asked).toEqual([["one", "_host"]])
    // What happened on the other machine is not told here.
    expect(ElMessage.success).not.toHaveBeenCalled()
  })

  describe("the reset cards of a GLM Coding Plan", () => {
    const CARDS = [
      { id: "week:1", kind: "week", expires_at: NOW + 60 },
      { id: "five_hour:2", kind: "five_hour", expires_at: NOW + 120 },
      { id: "week:3", kind: "week", expires_at: NOW + 180 },
    ]
    let asked
    let cards
    beforeEach(() => {
      asked = []
      cards = [...CARDS]
      server.backends.push(known("glm-coding", { has_token: true, plan_windows: true }))
      server.plan = async () => ({
        status: "ok",
        captured_at: NOW,
        windows: [{ name: "", minutes: 300, used_percent: 90, resets_at: NOW + 60 }],
        reset_cards: cards,
      })
      server.useCard = async (...args) => {
        asked.push(args)
        cards = cards.filter((card) => card.id !== args[1])
        return { outcome: "used" }
      }
    })
    const listed = () => row("glm-coding").findAll("[data-reset-card]")
    const buttons = () => row("glm-coding").findAll("[data-reset-card-use]")

    it("offers of each kind the one that expires first, and uses it only after the question", async () => {
      const question = vi.spyOn(ElMessageBox, "confirm").mockRejectedValue("cancel")
      await open()
      expect(row("glm-coding").text()).toContain("providers.window.hours 5")
      expect(
        listed().map((one) => [one.text().split(" ")[0], one.find("button").exists()]),
      ).toEqual([
        [expect.stringContaining("providers.cards.week"), true],
        [expect.stringContaining("providers.cards.five_hour"), true],
        [expect.stringContaining("providers.cards.week"), false],
      ])
      await press(buttons()[0])
      expect(question.mock.calls[0][0]).toContain("providers.cards.ask.week")
      expect(asked).toEqual([])

      question.mockResolvedValue("confirm")
      await press(buttons()[0])
      expect(asked).toEqual([["glm-coding", "week:1", "_host"]])
      expect(ElMessage.success).toHaveBeenCalledTimes(1)
      expect(listed()).toHaveLength(2)
      expect(question).toHaveBeenCalledTimes(2)
    })

    it("asks once for a card that is pressed twice, and not for a machine left meanwhile", async () => {
      const answer = Promise.withResolvers()
      const question = vi.spyOn(ElMessageBox, "confirm").mockReturnValue(answer.promise)
      await open()
      await press(buttons()[0])
      await press(buttons()[1])
      expect(question).toHaveBeenCalledTimes(1)
      providers.lookAt("worker")
      answer.resolve("confirm")
      await flushPromises()
      expect(asked).toEqual([])
    })

    it.each([
      ["refused", async () => ({ outcome: "refused", message: "no" }), "error", "refusedWith no"],
      ["gone", async () => ({ outcome: "gone" }), "warning", "gone"],
      ["not reached", async () => ({ outcome: "unavailable" }), "error", "unavailable"],
      ["no answer", () => Promise.reject(new Error("timeout")), "warning", "unknown"],
      ["a fault of the server", http(502), "warning", "unknown"],
      ["no right to it", http(403), "error", "refused"],
    ])("says what became of the card: %s", async (_how, answer, kind, words) => {
      vi.spyOn(ElMessageBox, "confirm").mockResolvedValue("confirm")
      server.useCard = answer
      await open()
      await press(buttons()[0])
      expect(ElMessage[kind].mock.calls[0][0].trim()).toBe(`providers.cards.${words}`)
      expect(ElMessage.success).not.toHaveBeenCalled()
      expect(buttons()[0].attributes("disabled")).toBeUndefined()
    })
  })
})

describe("keys and own ones", () => {
  it("replaces a key: once, with the field open until it is there", async () => {
    const answer = Promise.withResolvers()
    const saved = []
    server.saveKey = (name, key, node) => {
      saved.push([name, key, node])
      return answer.promise
    }
    await open()
    await choose("deepseek", "key")
    const field = row("deepseek").get("input")
    await field.setValue("sk-new")
    await field.trigger("keydown", { key: "Enter" })
    await field.trigger("keydown", { key: "Enter" })
    expect(row("deepseek").find("input").exists()).toBe(true)
    answer.resolve({})
    await flushPromises()
    expect(saved).toEqual([["deepseek", "sk-new", "_host"]])
    expect(row("deepseek").find("input").exists()).toBe(false)
  })

  it("deletes a key only after the question, and the company can be added again", async () => {
    const confirm = vi.spyOn(ElMessageBox, "confirm").mockRejectedValueOnce("cancel")
    await open()
    await choose("deepseek", "delete-key")
    expect(rows()).toContain("deepseek")
    confirm.mockResolvedValueOnce("confirm")
    await choose("deepseek", "delete-key")
    expect(rows()).not.toContain("deepseek")
    expect(test("company-deepseek").exists()).toBe(true)
  })

  it("lets an own server go without a key until it does", async () => {
    server.backends.push(own("home"))
    await open()
    expect(stateOf("home")).toBe("waits")
    await press(row("home").get('[data-control="key.edit:home"]'))
    await press(row("home").get("[data-testid=no-key]"))
    expect(stateOf("home")).toBe("ready")
  })

  it.each([
    ["openai", "gemini", "anthropic", { api_dialect: "anthropic" }],
    ["openai", "gemini", null, { api_dialect: null }],
    ["anthropic", "gemini", null, { api_dialect: null }],
  ])(
    "saves the kind %s with the dialect that was meant",
    async (kind, before, chosen, expected) => {
      server.backends.push(own("home", { api_dialect: before, effective_api_dialect: "gemini" }))
      await open()
      await choose("home", "edit")
      const form = row("home").element.parentElement.querySelector('[data-control="provider.name"]')
      expect(form).not.toBeNull()
      const fields = shown.getComponent({ name: "BackendForm" })
      if (kind === "openai") fields.vm.$emit("update-field", { key: "api_dialect", value: chosen })
      else fields.vm.$emit("update-field", { key: "backend_type", value: kind })
      fields.vm.$emit("save")
      await flushPromises()
      expect(server.saved).toEqual([
        expect.objectContaining({ name: "home", backend_type: kind, ...expected }),
      ])
      expect(server.saved[0]).not.toHaveProperty("effective_api_dialect")
    },
  )

  it("shows the completed address of one that was just saved", async () => {
    server.backends.push(own("home", { base_url: "https://a.test", has_token: true }))
    const answer = Promise.withResolvers()
    server.look = () => answer.promise
    await open()
    await choose("home", "edit")
    shown.getComponent({ name: "BackendForm" }).vm.$emit("save")
    await flushPromises()
    server.named("home").base_url = "https://a.test/v1"
    answer.resolve({ ok: true, title: "it answers", base_url: "https://a.test/v1" })
    await flushPromises()
    expect(row("home").text()).toContain("https://a.test/v1")
    expect(row("home").text()).toContain("it answers")
  })

  it("removes an own one after the question, which goes with the page", async () => {
    server.backends.push(own("home", { has_token: true }))
    const close = vi.spyOn(ElMessageBox, "close").mockImplementation(() => {})
    const answers = [Promise.withResolvers(), Promise.withResolvers()]
    vi.spyOn(ElMessageBox, "confirm").mockImplementation(() => answers.at(0).promise)
    await open()
    await choose("home", "remove")
    shown.unmount()
    expect(close).toHaveBeenCalledOnce()
    answers.shift().resolve()
    await flushPromises()
    expect(server.named("home")).toBeTruthy()
    await open()
    await choose("home", "remove")
    answers.at(0).resolve()
    await flushPromises()
    expect(rows()).not.toContain("home")
  })
})

describe("what can be added", () => {
  it("connects a company by its name and says so above its row", async () => {
    await open()
    await press(test("company-gemini"))
    await test("company-key-gemini").get("input").setValue(" AIza-made-up ")
    server.events = [
      { type: "attempt", attempt: "1" },
      {
        type: "done",
        name: "Gemini",
        stays: true,
        connected: said("Gemini is connected."),
        text: said("New sessions use it."),
      },
    ]
    server.named("gemini").has_token = true
    await test("company-key-gemini").get("form").trigger("submit")
    await flushPromises()
    await flushPromises()
    expect(server.asked).toEqual([{ kind: "key", key: "AIza-made-up", provider: "gemini" }])
    // The page speaks of the provider, never of the model of new sessions.
    expect(test("provider-added").text()).toBe("Gemini is connected.")
    expect(rows()).toContain("gemini")
    expect(test("company-gemini").exists()).toBe(false)
  })

  const FOUND = {
    program: source("program", {
      id: "program:claude-code",
      provider: "claude-code",
      installs: true,
    }),
    login: source("grok-cli", { id: "grok-cli:grok-subscription", provider: "grok-subscription" }),
    server: source("server", { id: "server:9", base_url: "http://127.0.0.1:9/v1", models: ["a"] }),
  }
  it.each([
    ["program", known("claude-code", { built_in: false, source: "package", available: true })],
    ["login", known("grok-subscription", { backend_type: "grok-subscription", available: true })],
    ["server", own("home", { base_url: "http://localhost:9/v1/", available: true })],
  ])("offers a connected %s no more, not even for a moment", async (kind, backend) => {
    const view = server.view()
    const found = Object.values(FOUND)
    server.view = () => ({ ...view, found })
    await open()
    server.events = [
      { type: "attempt", attempt: "1" },
      { type: "done", name: "It", text: said("It is there.") },
    ]
    const { promise, resolve } = Promise.withResolvers()
    server.reading = promise
    server.backends.push(backend)
    await press(test(`setup-source-${FOUND[kind].id}`).get("button"))
    // Until the providers are read, the attempt stands in place of what is offered.
    expect(test("setup-sources").exists()).toBe(false)
    resolve()
    await flushPromises()
    await flushPromises()
    expect(test("provider-added").exists()).toBe(true)
    const offered = found.filter(({ id }) => test(`setup-source-${id}`).exists())
    expect(offered).toEqual(found.filter((one) => one !== FOUND[kind]))
  })

  it("leaves the key of an own one at hand once it was added, also of one that needs none", async () => {
    await open()
    await press(shown.get('[data-control="setup.way:address"]'))
    await press(test("provider-own"))
    const form = shown.getComponent({ name: "BackendForm" })
    form.vm.$emit("update-field", { key: "name", value: "home" })
    server.backends.push(own("home", { available: true }))
    form.vm.$emit("save")
    await flushPromises()
    await flushPromises()
    expect(stateOf("home")).toBe("ready")
    expect(test("provider-added").exists()).toBe(true)
    // A guide finds it without its name.
    expect(row("home").find('[data-control-as="provider.key"]').exists()).toBe(true)
  })

  it.each([
    ["a company without a key", "provider:openai", () => test("company-key-openai").exists()],
    [
      "one that is there",
      "provider:deepseek",
      () => row("deepseek").find('[data-control="key.edit:deepseek"]').exists(),
    ],
    ["an own one", "own-providers", () => test("provider-own").exists()],
  ])("opens what a link asks for: %s", async (_what, anchor, isOpen) => {
    await open()
    expect(isOpen()).toBe(false)
    askedAnchor.value = anchor
    await flushPromises()
    expect(isOpen()).toBe(true)
  })

  it("gives another machine a key without trying it on this one", async () => {
    const saved = []
    server.saveKey = async (...args) => void saved.push(args)
    await open()
    providers.lookAt("worker")
    await flushPromises()
    await press(test("company-gemini"))
    await test("company-key-gemini").get("input").setValue("AIza-made-up")
    await test("company-key-gemini").get("form").trigger("submit")
    await flushPromises()
    expect(saved).toEqual([["gemini", "AIza-made-up", "worker"]])
    expect(server.asked).toEqual([])
  })
})
