import { flushPromises, mount } from "@vue/test-utils"
import ElementPlus from "element-plus"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeAll, beforeEach, expect, it, vi } from "vitest"

const { gems, market } = vi.hoisted(() => ({ gems: {}, market: {} }))
vi.mock("@/state/gems/api", () => ({ gemsAPI: gems }))
vi.mock("@/features/catalog/store/marketplaceApi", () => ({ marketplaceAPI: market }))

import ChatApps from "@/features/gems/tell/chat/ChatApps.vue"
import { stepParts } from "@/features/gems/tell/chat/steps"
import { fakeGemsAPI } from "@/features/gems/testing"
import { useAuthStore } from "@/platform/hosts/auth"
import { useLocaleStore } from "@/platform/i18n/locale"
import { loadLocale } from "@/platform/i18n/locales"

beforeAll(() => Promise.all(["ja", "zh-TW"].map(loadLocale)))

const APP = {
  name: "discord",
  title: "Discord",
  package: "kt-biome",
  steps: ["Open [its page](https://discord.com/developers).", "Press **Reset Token**."],
}
const BOT = {
  id: "l1",
  app: "discord",
  name: "Rubybot",
  owner: "ann",
  invite_url: "https://discord.com/invite",
  pair: null,
  state: "connected",
  problems: [],
  places: [],
}
const PLACE = {
  key: "k1",
  id: "a/b",
  address: "work",
  where: "Office",
  kind: "group",
  everybody: false,
  people: { ann: "Ann" },
  collect_seconds: 10,
  shows_typing: true,
  passers_by: { eve: "Eve" },
  problem: null,
}

let wrapper
async function open(props = {}) {
  wrapper = mount(ChatApps, { props: { id: "ruby", ...props }, global: { plugins: [ElementPlus] } })
  await flushPromises()
}
const part = (name) => wrapper.find(`[data-test="${name}"]`)

beforeEach(() => {
  vi.useFakeTimers()
  setActivePinia(createPinia())
  Object.assign(gems, fakeGemsAPI())
})
afterEach(() => {
  wrapper.unmount()
  vi.useRealTimers()
})

it("connects a bot, then looks soon for the place where somebody writes to it", async () => {
  gems.chat.mockResolvedValue({ apps: [APP], links: [] })
  useLocaleStore().locale = "ja"
  await open()
  await part("gem-chat-add").trigger("click")
  const link = part("gem-chat-connect").find("a")
  expect([link.text(), link.attributes("href")]).toEqual([
    "its page",
    "https://discord.com/developers",
  ])
  // no browser offers to save it as a password, and none keeps it for the next form
  expect(part("gem-chat-token").attributes()).toMatchObject({ type: "text", autocomplete: "off" })

  gems.addBot.mockRejectedValueOnce({ response: { data: { detail: "Copy it again." } } })
  await part("gem-chat-token").setValue(" wrong ")
  await part("gem-chat-connect").trigger("submit")
  await flushPromises()
  expect(part("gem-chat-error").text()).toBe("Copy it again.")
  expect(part("gem-chat-connect").exists()).toBe(true)

  gems.chat.mockResolvedValue({ apps: [APP], links: [BOT] })
  await part("gem-chat-token").setValue(" t0k ")
  await part("gem-chat-connect").trigger("submit")
  await flushPromises()
  expect(gems.addBot).toHaveBeenLastCalledWith("ruby", {
    app: "discord",
    token: "t0k",
    language: "ja",
  })
  expect(part("gem-chat-connect").exists()).toBe(false)
  expect(part("gem-chat-error").exists()).toBe(false)
  expect(part("gem-chat-write").text()).toContain("@Rubybot")

  gems.chat.mockResolvedValue({ apps: [APP], links: [{ ...BOT, places: [PLACE] }] })
  await vi.advanceTimersByTimeAsync(10_000)
  expect(part("gem-chat-place-work").exists()).toBe(true)
  expect(part("gem-chat-write").exists()).toBe(false)
})

it("shows the code its owner still has to send", async () => {
  const pair = { code: "ruby-4711", url: "https://t.me/x", qr: { size: 9, path: "M1 1h1v1h-1z" } }
  gems.chat.mockResolvedValue({ apps: [APP], links: [{ ...BOT, pair }] })
  await open()
  expect(part("gem-chat-pair").text()).toContain("ruby-4711")
  expect(part("gem-chat-qr").find("path").attributes("d")).toBe("M1 1h1v1h-1z")
  expect(part("gem-chat-write").exists()).toBe(false)
})

it("changes who is heard in a place, and what the place is for", async () => {
  gems.chat.mockResolvedValue({ apps: [APP], links: [{ ...BOT, places: [PLACE] }] })
  await open()
  const sent = () => gems.changePlace.mock.calls.at(-1)
  expect(part("gem-chat-unheard").text()).toContain("Eve")
  await part("gem-chat-hear-eve").trigger("click")
  expect(sent()).toEqual(["ruby", "l1", "a/b", { people: { ann: "Ann", eve: "Eve" } }])
  await part("gem-chat-unhear-ann").trigger("click")
  expect(sent()[3]).toEqual({ people: {} })
  await part("gem-chat-everybody").trigger("click")
  expect(sent()[3]).toEqual({ everybody: true })
  await part("gem-chat-collect").setValue("3")
  expect(sent()[3]).toEqual({ collect_seconds: 3 })
  await part("gem-chat-collect").setValue("")
  expect(sent()[3]).toEqual({ collect_seconds: null })
  expect(part("gem-chat-collect").element.value).toBe("10")
  const calls = gems.changePlace.mock.calls.length
  await part("gem-chat-group").trigger("click")
  expect(gems.changePlace.mock.calls).toHaveLength(calls)
  await part("gem-chat-mine").trigger("click")
  expect(sent()[3]).toEqual({ kind: "mine" })
  await part("gem-chat-forget").trigger("click")
  expect(gems.removePlace).toHaveBeenCalledWith("ruby", "l1", "a/b")
})

it("shows nobody to listen to in a place that is only mine", async () => {
  const mine = { ...PLACE, kind: "mine", people: {}, passers_by: {} }
  gems.chat.mockResolvedValue({ apps: [APP], links: [{ ...BOT, places: [mine] }] })
  await open()
  expect(part("gem-chat-everybody").exists()).toBe(false)
  expect(part("gem-chat-unheard").exists()).toBe(false)
})

it("says what is wrong with a bot, checks again and disconnects", async () => {
  const problems = [{ text: "The token does not work any more.", key: "", values: {} }]
  gems.chat.mockResolvedValue({ apps: [APP], links: [{ ...BOT, state: "problem", problems }] })
  await open()
  expect(part("gem-chat-bot-l1").text()).toContain(problems[0].text)
  await part("gem-chat-check").trigger("click")
  expect(gems.checkBot).toHaveBeenCalledWith("ruby", "l1")
  await part("gem-chat-disconnect").trigger("click")
  expect(gems.removeBot).toHaveBeenCalledWith("ruby", "l1")
})

const PROBLEM = {
  text: "No [page](https://a.b).",
  key: "gone",
  values: { page: "https://discord.com/x" },
}
it.each([
  ["as the package says it", { gone: "打開 [它的頁面]({page})。" }, "打開 它的頁面。"],
  ["in English where the package has no such words", {}, "No page."],
])("says what is refused %s", async (_, words, shown) => {
  const app = { ...APP, errors_i18n: { "zh-TW": words } }
  const link = { ...BOT, problems: [PROBLEM], places: [{ ...PLACE, problem: PROBLEM }] }
  gems.chat.mockResolvedValue({ apps: [app], links: [link] })
  gems.checkBot.mockRejectedValue({ response: { data: { detail: "-", problem: PROBLEM } } })
  useLocaleStore().locale = "zh-TW"
  await open()
  await part("gem-chat-check").trigger("click")
  await flushPromises()
  for (const name of ["gem-chat-bot-l1", "gem-chat-place-work", "gem-chat-error"])
    expect(part(name).text()).toContain(shown)
  if (words.gone)
    expect(part("gem-chat-error").find("a").attributes("href")).toBe(PROBLEM.values.page)
})

it("names the package when no chat app is installed, and is gone where KT has none", async () => {
  await open()
  expect(part("gem-chat-none").text()).toContain("kt-biome")
  wrapper.unmount()
  gems.chat.mockRejectedValue({ response: { status: 404 } })
  await open({ begin: true })
  expect(part("gem-chat").exists()).toBe(false)
  const asked = gems.chat.mock.calls.length
  await vi.advanceTimersByTimeAsync(60_000)
  expect(gems.chat.mock.calls).toHaveLength(asked)
})

it("shows the bot that is there, not the form for another, to one who comes for it", async () => {
  gems.chat.mockResolvedValue({ apps: [APP], links: [BOT] })
  await open({ begin: true })
  expect(part("gem-chat-bot-l1").exists()).toBe(true)
  expect(part("gem-chat-connect").exists()).toBe(false)
})

it("installs the package with the chat apps where it stands and goes on to connect", async () => {
  const biome = { name: "kt-biome", versions: [{ tag: "v9" }] }
  market.listPackages = async () => ({ packages: [biome] })
  market.install = vi.fn(async () => {
    gems.chat.mockResolvedValue({ apps: [APP], links: [] })
    return { name: "kt-biome" }
  })
  await open()
  await part("gem-chat-install").trigger("click")
  await flushPromises()
  await wrapper
    .findComponent({ name: "InstallConfirmModal" })
    .findComponent({ name: "ElDialog" })
    .find('[data-control="package.confirm"]')
    .trigger("click")
  await flushPromises()
  expect(market.install).toHaveBeenCalledWith({ spec: "@kt-biome", onNode: "_host" })
  expect(part("gem-chat-connect").text()).toContain("Reset Token")
})

it("leaves the package to the administrator where the user may not install", async () => {
  vi.spyOn(useAuthStore(), "mayChangeHost", "get").mockReturnValue(false)
  await open()
  expect(part("gem-chat-none").exists()).toBe(true)
  expect(part("gem-chat-install").exists()).toBe(false)
})

it("tells the steps in the language of the page where the app has it", async () => {
  const steps_i18n = { "zh-TW": ["打開頁面。"] }
  gems.chat.mockResolvedValue({ apps: [{ ...APP, steps_i18n }], links: [] })
  await open({ begin: true })
  expect(part("gem-chat-connect").text()).toContain("Reset Token")
  useLocaleStore().locale = "zh-TW"
  await flushPromises()
  expect(part("gem-chat-connect").text()).toContain("打開頁面。")
  expect(part("gem-chat-connect").text()).not.toContain("Reset Token")
})

it("says of an app that loses what is written while KT is off, before and after it is connected", async () => {
  const lossy = { ...APP, catches_up: false }
  gems.chat.mockResolvedValue({ apps: [lossy], links: [] })
  await open({ begin: true })
  expect(part("gem-chat-missed").exists()).toBe(true)
  gems.chat.mockResolvedValue({ apps: [{ ...APP, catches_up: true }], links: [] })
  await open({ begin: true })
  expect(part("gem-chat-missed").exists()).toBe(false)
})

it("draws only links and bold text of a step", () => {
  expect(stepParts("Press **Copy** in [it](https://a.b/c), not [x](javascript:1)")).toEqual([
    { text: "Press " },
    { text: "Copy", bold: true },
    { text: " in " },
    { text: "it", href: "https://a.b/c" },
    { text: ", not [x](javascript:1)" },
  ])
})

it("asks for each part of a token", async () => {
  const app = { ...APP, name: "qq", title: "QQ", token_parts: ["AppID", "AppSecret"] }
  gems.chat.mockResolvedValue({ apps: [app], links: [] })
  gems.addBot.mockResolvedValue({})
  await open()
  await part("gem-chat-add").trigger("click")
  expect(part("gem-chat-token").attributes()).toMatchObject({ type: "text", placeholder: "AppID" })
  expect(part("gem-chat-token-1").attributes()).toMatchObject({
    type: "text",
    "data-lpignore": "true",
    placeholder: "AppSecret",
  })
  await part("gem-chat-token").setValue(" 1020 ")
  await part("gem-chat-token-1").setValue(" s3cret ")
  await part("gem-chat-connect").trigger("submit")
  await flushPromises()
  expect(gems.addBot.mock.calls.at(-1)[1]).toMatchObject({ app: "qq", token: "1020:s3cret" })
})

it("says what waits in a place, and how to link a group", async () => {
  const why = { text: "Only after you wrote.", key: "window", values: {} }
  const place = { ...PLACE, waits: { count: 2, why } }
  gems.chat.mockResolvedValue({
    apps: [APP],
    links: [{ ...BOT, place_code: "c0de42", places: [place] }],
  })
  await open()
  expect(part("gem-chat-waits").text()).toContain("to be sent: 2.")
  expect(part("gem-chat-waits").text()).toContain("Only after you wrote.")
  expect(part("gem-chat-place-code").text()).toContain(`@${BOT.name} c0de42`)
})
