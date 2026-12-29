/** The switch, the question about a device, and a paired device's own view, over a fake server. */

import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

const server = vi.hoisted(() => ({ self: null, status: null, asked: [], fail: null }))

vi.mock("@/state/remote/api", () => {
  const act = (name) =>
    vi.fn(async (...args) => {
      server.asked.push([name, ...args])
      if (server.fail) throw server.fail
      return server.status
    })
  return {
    remoteAccessAPI: {
      self: vi.fn(async () => server.self),
      status: act("status"),
      open: act("open"),
      download: act("download"),
      logIn: act("logIn"),
      setUp: act("setUp"),
      forgetSetup: act("forgetSetup"),
      close: act("close"),
      newCode: act("newCode"),
      newPageCode: act("newPageCode"),
      answer: act("answer"),
      setPublic: act("setPublic"),
      removeDevice: act("removeDevice"),
      leave: act("leave"),
      elsewhere: vi.fn(async (address) => {
        server.asked.push(["elsewhere", address])
        return { link: "#elsewhere=t1" }
      }),
    },
  }
})
const poller = vi.hoisted(() => ({ callback: null, running: false }))
vi.mock("@/platform/ws/serverChanges/poller", () => ({
  createChangePoller: (kind, callback) => {
    expect(kind).toBe("remote_access")
    poller.callback = callback
    return {
      start: () => {
        poller.running = true
        callback()
      },
      stop: () => (poller.running = false),
    }
  },
}))
vi.mock("element-plus", async (original) => ({
  ...(await original()),
  ElMessageBox: { confirm: vi.fn(async () => true) },
}))

import { ElMessageBox } from "element-plus"

import DeviceRequest from "./DeviceRequest.vue"
import RemoteSection from "./RemoteSection.vue"
import { registerBuiltinSettingsSections } from "@/features/settings/builtinSections"
import { visibleSettingsSections } from "@/state/settings/settingsSectionRegistry"
import { useRemoteAccessStore } from "@/state/remote/remoteAccess"
import { toPairing } from "@/platform/api/refusals"
import { useAuthStore } from "@/platform/hosts/auth"

const HERE = { can_manage: true, at_computer: true, device: null }
const PHONE = {
  can_manage: true,
  can_answer: true,
  at_computer: false,
  device: { id: "d1", name: "iPad, Safari" },
}
/** A page in the network of a KT without a login. */
const UNKNOWN = { ...PHONE, can_answer: false, device: null }
const CLOSED = {
  state: "closed",
  way: null,
  address: null,
  reason: null,
  code: null,
  code_voided: false,
  request: null,
  devices: [],
  ways: [{ id: "home", experimental: false, missing: null }],
  pages: { offered: true, refused: null, code: null },
}
const OPEN = {
  ...CLOSED,
  state: "open",
  way: "home",
  address: "http://192.168.1.5:8031",
  code: {
    link: "http://192.168.1.5:8031/#pair=abc",
    qr: { size: 29, path: "M2 2h1v1h-1z" },
    seconds_left: 90,
  },
}
/** The same, seen by a device that came in by it. */
const HERE_OPEN = { ...OPEN, address: window.location.origin }
const REQUEST = { id: "r1", number: "4821", device: "iPhone, Safari", seconds_left: 100 }

const stubs = {
  "el-input": {
    props: ["modelValue"],
    emits: ["update:modelValue"],
    template:
      '<input :value="modelValue" @input="$emit(`update:modelValue`, $event.target.value)" />',
  },
  "el-dialog": {
    props: ["modelValue", "title", "beforeClose"],
    template:
      '<div v-if="modelValue"><h1>{{ title }}</h1><button data-action="close-window" @click="beforeClose?.()" /><slot /><slot name="footer" /></div>',
  },
}
let mounted = []

async function show(component) {
  const wrapper = mount(component, { global: { stubs } })
  mounted.push(wrapper)
  await flushPromises()
  return wrapper
}

const button = (wrapper, action) => wrapper.find(`[data-action="${action}"]`)

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["setInterval", "clearInterval", "Date"] })
  setActivePinia(createPinia())
  Object.assign(server, { self: HERE, status: CLOSED, asked: [], fail: null })
  poller.running = false
})

afterEach(() => {
  mounted.forEach((wrapper) => wrapper.unmount())
  mounted = []
  vi.useRealTimers()
})

describe("at the computer", () => {
  it("opens, shows the code, and asks again when its time is over", async () => {
    await show(DeviceRequest)
    const section = await show(RemoteSection)
    expect(section.find("[data-qr]").exists()).toBe(false)
    server.status = { ...CLOSED, state: "opening", way: "home" }
    await button(section, "open").trigger("click")
    await flushPromises()
    expect(server.asked).toContainEqual(["open", "home"])
    expect(section.find("[data-qr]").exists()).toBe(false)
    server.status = OPEN
    await vi.advanceTimersByTimeAsync(1000)
    await flushPromises()
    expect(section.get("[data-qr] path").attributes("d")).toBe(OPEN.code.qr.path)
    const above = section.findAll("[data-place=pairing], [data-place=ways]")
    expect(above[0].find("[data-qr]").exists()).toBe(true)
    expect(section.get("[data-link]").text()).toBe(OPEN.code.link)
    expect(section.get("[data-left]").text()).toContain("1:30")
    await vi.advanceTimersByTimeAsync(60000)
    expect(section.get("[data-left]").text()).toContain("0:30")

    const before = server.asked.length
    server.status = { ...OPEN, code: null }
    await vi.advanceTimersByTimeAsync(31000)
    await flushPromises()
    expect(server.asked.slice(before)).toEqual([["status"]])
    expect(section.find("[data-qr]").exists()).toBe(false)
    await button(section, "code").trigger("click")
    expect(server.asked.at(-1)).toEqual(["newCode"])
    server.status = CLOSED
    await button(section, "close").trigger("click")
    await flushPromises()
    expect(server.asked.at(-1)).toEqual(["close", "home"])
    expect(button(section, "open").exists()).toBe(true)
  })

  it.each([
    ["allow", true],
    ["refuse", false],
  ])("asks about a device with its number: %s", async (action, allow) => {
    const dialog = await show(DeviceRequest)
    expect(dialog.find("[data-number]").exists()).toBe(false)
    server.status = { ...OPEN, code: null, request: REQUEST }
    await poller.callback()
    await vi.dynamicImportSettled()
    await flushPromises()
    expect(dialog.text()).toContain("iPhone, Safari")
    expect(dialog.get("[data-number]").text()).toBe("4821")
    server.status = OPEN
    await button(dialog, action).trigger("click")
    await flushPromises()
    expect(server.asked).toContainEqual(["answer", "r1", allow])
    expect(dialog.find("[data-number]").exists()).toBe(false)
  })

  it("lets the question wait, and asks it again from the settings", async () => {
    const dialog = await show(DeviceRequest)
    server.status = { ...OPEN, code: null, request: REQUEST }
    await poller.callback()
    await vi.dynamicImportSettled()
    await flushPromises()
    await button(dialog, "close-window").trigger("click")
    expect(dialog.find("[data-number]").exists()).toBe(false)
    await poller.callback()
    await flushPromises()
    expect(dialog.find("[data-number]").exists()).toBe(false)
    expect(server.asked.some(([what]) => what === "answer")).toBe(false)

    const section = await show(RemoteSection)
    expect(section.text()).toContain("iPhone, Safari waits for your answer")
    expect(button(section, "code").exists()).toBe(false)
    await button(section, "answer").trigger("click")
    await flushPromises()
    expect(dialog.get("[data-number]").text()).toBe("4821")

    await button(dialog, "close-window").trigger("click")
    server.status = { ...server.status, request: { ...REQUEST, id: "r2", number: "1111" } }
    await poller.callback()
    await flushPromises()
    expect(dialog.get("[data-number]").text()).toBe("1111")
  })

  it("says why it is closed or cannot open", async () => {
    server.status = { ...CLOSED, way: "home", reason: "network_changed" }
    await show(DeviceRequest)
    const section = await show(RemoteSection)
    expect(section.get("[data-row-status]").text()).toContain("another network address")
    server.status = { ...CLOSED, ways: [{ id: "home", missing: "no_network" }] }
    await poller.callback()
    await flushPromises()
    expect(section.get("[data-row-status]").text()).toContain("network")
    expect(button(section, "open").attributes("disabled")).toBeDefined()
  })

  it("says what the program of a way is, downloads it, and shows how it goes", async () => {
    const missing = { name: "cloudflared 1", source: "github.com/x", size: 56e6, done: null }
    const way = { id: "cloudflare_quick", experimental: true, missing: "program_missing" }
    const having = (download) => ({ ...CLOSED, ways: [{ ...way, download }] })
    server.status = having({ ...missing, reason: null })
    await show(DeviceRequest)
    const section = await show(RemoteSection)
    expect(section.find("[data-experimental]").exists()).toBe(true)
    expect(button(section, "open").exists()).toBe(false)

    for (const fact of ["github.com/x", "56 MB", "cloudflare.com/website-terms"])
      expect(section.get("[data-row-status]").text()).toContain(fact)

    server.status = having({ ...missing, done: 14e6, reason: null })
    await button(section, "download").trigger("click")
    await flushPromises()
    expect(server.asked).toContainEqual(["download", "cloudflare_quick"])
    expect(section.get("[data-row-status]").text()).toContain("14 of 56 MB")
    expect(button(section, "download").attributes("disabled")).toBeDefined()

    server.status = having({ ...missing, reason: "fingerprint_wrong" })
    await poller.callback()
    await flushPromises()
    expect(section.get("[data-row-status]").classes()).toContain("text-coral-shadow")
    const ready = { ...CLOSED, ways: [{ ...way, missing: null, download: null }] }
    server.status = ready
    await poller.callback()
    await flushPromises()
    server.status = { ...ready, state: "opening", way: way.id }
    await button(section, "open").trigger("click")
    await flushPromises()
    expect(server.asked.at(-1)).toEqual(["open", "cloudflare_quick"])
    expect(section.get("[data-row-status]").text()).toContain("up to a minute")
  })

  it("sets a fixed address up step by step, and starts over after asking", async () => {
    const way = { id: "cloudflare_fixed", fixed: true, missing: "setup_needed", address: null }
    const at = (setup) => ({
      ...CLOSED,
      ways: [{ ...way, setup: { busy: false, link: null, reason: null, detail: "", ...setup } }],
    })
    server.status = at({ step: "login" })
    await show(DeviceRequest)
    const section = await show(RemoteSection)
    expect(section.find("[data-setup]").exists()).toBe(false)
    await button(section, "set-up").trigger("click")
    server.status = at({ step: "login", busy: true, link: "https://login.example/x" })
    await section.get("[data-setup]").trigger("submit")
    await flushPromises()
    expect(server.asked.at(-1)).toEqual(["logIn", "cloudflare_fixed"])
    expect(section.get("[data-login-link]").attributes("href")).toBe("https://login.example/x")
    expect(button(section, "setup").attributes("disabled")).toBeDefined()

    const wrong = { reason: "wrong_domain", detail: "mine.example" }
    server.status = at({ step: "name", ...wrong })
    await poller.callback()
    await flushPromises()
    expect(section.get("[data-setup-problem]").text()).toContain("mine.example")
    expect(button(section, "setup").attributes("disabled")).toBeDefined()
    await section.get('[data-field="name"]').setValue("kt.mine.example")
    const address = "https://kt.mine.example"
    server.status = { ...CLOSED, ways: [{ ...way, missing: null, setup: null, address }] }
    await section.get("[data-setup]").trigger("submit")
    await flushPromises()
    expect(server.asked.at(-1)[2]).toMatchObject({ name: "kt.mine.example" })
    expect(section.get("[data-address]").text()).toBe(address)

    expect(button(section, "forget").text()).toBe("Set up again: removes this address")
    const device = (id, place) => ({ id, name: id, place, used_at: 0, connected: false })
    const devices = [device("a", address), device("b", address), device("c", "home")]
    server.status = { ...server.status, devices }
    await poller.callback()
    await flushPromises()
    expect(button(section, "forget").text()).toContain("its paired devices (2)")
    ElMessageBox.confirm.mockClear()
    await button(section, "forget").trigger("click")
    await flushPromises()
    expect(ElMessageBox.confirm).not.toHaveBeenCalled()
    expect(server.asked).toContainEqual(["forgetSetup", "cloudflare_fixed"])
  })

  it("takes an ngrok key once and says in words what is wrong with it", async () => {
    const setup = { step: "key", busy: false, link: null, reason: null, detail: "" }
    const way = { id: "ngrok", fixed: true, missing: "setup_needed", address: null, setup }
    server.status = { ...CLOSED, ways: [way] }
    await show(DeviceRequest)
    const section = await show(RemoteSection)
    await button(section, "set-up").trigger("click")
    const key = section.get('[data-field="key"]')
    await key.setValue("abc")
    const detail = { error: "key_invalid", message: "key_invalid" }
    server.fail = { response: { data: { detail } } }
    await section.get("[data-setup]").trigger("submit")
    await flushPromises()
    const alerts = section.findAll('[role="alert"]')
    expect(alerts.map((alert) => alert.text())).toEqual(["This does not look like an ngrok key."])
    expect(section.get("[data-setup]").find('[role="alert"]').exists()).toBe(true)
    expect(key.element.value).toBe("abc")
    server.fail = null
    await section.get("[data-setup]").trigger("submit")
    await flushPromises()
    expect(key.element.value).toBe("")

    const refused = { way: "ngrok", reason: "key_refused", reason_detail: "ERR_NGROK_105" }
    const ready = { ...way, missing: null, setup: null }
    server.status = { ...CLOSED, ...refused, ways: [ready] }
    await poller.callback()
    await flushPromises()
    expect(section.get("[data-row-status]").text()).toContain("ERR_NGROK_105")
    expect(section.find("[data-shared-address]").exists()).toBe(false)
    const taken = { ...ready, stop_other: "kt mcp-serve stop" }
    server.status = { ...CLOSED, ...refused, ways: [taken] }
    await poller.callback()
    await flushPromises()
    expect(section.get("[data-shared-address]").text()).toContain("only one of the two")
    server.status = { ...CLOSED, ways: [{ ...way, missing: "ngrok_missing", setup: null }] }
    await poller.callback()
    await flushPromises()
    expect(section.get("[data-row-status]").text()).toContain("ngrok.com/download")
    expect(button(section, "open").attributes("disabled")).toBeDefined()
  })

  it("lists devices and removes one at once", async () => {
    const used_at = Date.now() / 1000 - 7200
    const devices = [
      { id: "d1", name: "iPad, Safari", used_at, connected: false },
      { id: "d2", name: "", used_at, connected: true, unused: true },
    ]
    server.status = { ...CLOSED, devices }
    await show(DeviceRequest)
    const section = await show(RemoteSection)
    expect(section.get('[data-device="d1"]').text()).toContain("2 hr. ago")
    expect(section.get('[data-device="d1"]').find("[data-row-status]").exists()).toBe(false)
    expect(section.get('[data-device="d2"]').text()).toContain("Unknown device")
    expect(section.get('[data-device="d2"]').text()).toContain("Not used for 90 days")
    expect(section.text()).toContain("cut off at once and has to pair again")
    ElMessageBox.confirm.mockClear()
    server.status = CLOSED
    await section.get('[data-device="d1"] button').trigger("click")
    await flushPromises()
    expect(ElMessageBox.confirm).not.toHaveBeenCalled()
    expect(server.asked).toContainEqual(["removeDevice", "d1"])
    expect(section.find("[data-device]").exists()).toBe(false)
  })

  it("opens and closes several side by side, with one code that leads to each", async () => {
    const quick = "https://calm-owl.trycloudflare.com"
    const one = (way, address, state = "open") => ({ way, address, state, reason: null })
    const link = (way, address) => ({
      way,
      link: `${address}/#pair=abc`,
      qr: { size: 9, path: way },
    })
    const ways = ["home", "cloudflare_quick"].map((id) => ({ id, missing: null }))
    const home = one("home", OPEN.address)
    const both = {
      ...OPEN,
      ways,
      way: "cloudflare_quick",
      address: quick,
      openings: [one("cloudflare_quick", quick), home],
      code: {
        ...OPEN.code,
        links: [link("cloudflare_quick", quick), link("home", OPEN.address)],
      },
    }
    server.status = { ...OPEN, ways, openings: [home] }
    await show(DeviceRequest)
    const section = await show(RemoteSection)
    const row = (way) => section.get(`[data-way="${way}"]`)
    expect(section.find("[data-test=address-choice]").exists()).toBe(false)
    server.status = both
    await button(row("cloudflare_quick"), "open").trigger("click")
    await flushPromises()
    for (const way of ["home", "cloudflare_quick"])
      expect(button(row(way), "close").exists()).toBe(true)
    expect(section.get("[data-link]").text()).toContain(quick)
    await section.get('[data-address-way="home"]').trigger("click")
    expect(section.get("[data-link]").text()).toContain(OPEN.address)
    expect(section.get("[data-qr] path").attributes("d")).toBe("home")

    // One is lost, the other one stays as it is.
    const lost = { ...one("cloudflare_quick", null, "waiting"), reason: "tunnel_ended" }
    server.status = {
      ...both,
      openings: [lost, home],
      code: { ...OPEN.code, links: [link("home", OPEN.address)] },
    }
    await poller.callback()
    await flushPromises()
    expect(row("cloudflare_quick").text()).toContain("tries again by itself")
    expect(row("home").text()).toContain("Only paired devices get in")
    server.status = { ...both, openings: [one("cloudflare_quick", quick)] }
    await button(row("home"), "close").trigger("click")
    await flushPromises()
    expect(server.asked.at(-1)).toEqual(["close", "home"])
    expect(button(row("home"), "open").exists()).toBe(true)
    expect(button(row("cloudflare_quick"), "close").exists()).toBe(true)
  })

  it("says that a lost address is tried again, and who has it", async () => {
    server.status = { ...OPEN, state: "waiting", reason: "tunnel_ended", code: null }
    await show(DeviceRequest)
    const section = await show(RemoteSection)
    expect(section.get("[data-row-status]").text()).toContain("tries again by itself")
    expect(button(section, "close").exists()).toBe(true)
    server.status = { ...server.status, reason: "open_elsewhere" }
    await poller.callback()
    await flushPromises()
    expect(section.get("[data-row-status]").text()).toContain("Another KT")
  })

  it("lets requests from the internet in with one click, and refuses them again", async () => {
    const rules = (more) => ({
      ...CLOSED,
      public: { login: false, allowed: false, refused: null, ...more },
    })
    server.status = rules()
    await show(DeviceRequest)
    const section = await show(RemoteSection)
    expect(section.find("[data-public]").exists()).toBe(false)
    server.status = rules({ refused: { name: "kt.example.com", at: Date.now() / 1000 } })
    await poller.callback()
    await flushPromises()
    expect(section.get('[data-public="refused"]').text()).toContain("kt.example.com")
    ElMessageBox.confirm.mockClear()
    server.status = rules({ allowed: true })
    await button(section, "allow-public").trigger("click")
    await flushPromises()
    expect(server.asked.at(-1)).toEqual(["setPublic", true, undefined])
    expect(ElMessageBox.confirm).not.toHaveBeenCalled()
    await button(section, "refuse-public").trigger("click")
    expect(server.asked.at(-1)).toEqual(["setPublic", false, undefined])
    server.status = rules({ allowed: true, login: true })
    await poller.callback()
    await flushPromises()
    expect(section.find("[data-public]").exists()).toBe(false)
  })

  it("lets the desktop app answer at one address, and takes it away in the same place", async () => {
    const rules = (more) => ({
      ...CLOSED,
      public: { login: false, allowed: false, refused: null, app: true, names: [], ...more },
    })
    const refused = { name: "pc.ts.net", address: "https://pc.ts.net", at: Date.now() / 1000 }
    server.status = rules({ refused })
    await show(DeviceRequest)
    const section = await show(RemoteSection)
    const offer = section.get('[data-public="refused"]').text()
    expect(offer).toContain("https://pc.ts.net")
    expect(offer).toContain("run commands on this computer")
    const second = { ...refused, name: "kt.example.com", address: "https://kt.example.com" }
    server.status = rules({ allowed: true, names: ["pc.ts.net"], refused: second })
    await button(section, "allow-public").trigger("click")
    await flushPromises()
    expect(server.asked.at(-1)).toEqual(["setPublic", true, "pc.ts.net"])
    expect(section.get('[data-public="refused"]').text()).toContain("kt.example.com")
    expect(section.get('[data-public="pc.ts.net"]').text()).toContain("pc.ts.net")
    await button(section, "take-away-name").trigger("click")
    expect(server.asked.at(-1)).toEqual(["setPublic", false, "pc.ts.net"])
  })

  it("shows a failed action and reads the switch again", async () => {
    await show(DeviceRequest)
    const section = await show(RemoteSection)
    server.fail = { response: { data: { detail: { error: "x", message: "taken" } } } }
    await button(section, "open").trigger("click")
    await flushPromises()
    expect(section.get('[role="alert"]').text()).toBe("taken")
    expect(server.asked.at(-1)).toEqual(["status"])
  })
})

describe("who sees it", () => {
  const listed = () => {
    registerBuiltinSettingsSections()
    return visibleSettingsSections().some((section) => section.id === "remote")
  }

  it.each([
    ["a page that KT does not know", UNKNOWN],
    ["a phone paired with an older server", { ...PHONE, can_answer: undefined }],
  ])("%s has the switch, but is not asked about a new device", async (_, self) => {
    server.self = self
    server.status = { ...OPEN, request: REQUEST, code: null }
    const dialog = await show(DeviceRequest)
    expect(poller.running).toBe(true)
    await vi.dynamicImportSettled()
    await flushPromises()
    expect(dialog.find("[data-number]").exists()).toBe(false)
    const section = await show(RemoteSection)
    expect(section.get("[data-waits-there]").text()).toContain("on a paired device")
    expect(button(section, "code").exists()).toBe(false)
  })

  it("a paired device has the switch too, and lets a new device in", async () => {
    const outside = "https://kt.example"
    server.self = { ...PHONE, elsewhere: [{ address: outside, way: "cloudflare_fixed" }] }
    server.status = { ...HERE_OPEN, request: REQUEST }
    const dialog = await show(DeviceRequest)
    expect(listed()).toBe(true)
    await vi.dynamicImportSettled()
    await flushPromises()
    expect(dialog.get("[data-number]").text()).toBe("4821")
    server.status = HERE_OPEN
    await button(dialog, "allow").trigger("click")
    await flushPromises()
    expect(server.asked).toContainEqual(["answer", "r1", true])
    const section = await show(RemoteSection)
    expect(section.text()).toContain("iPad, Safari")
    expect(section.get("[data-row-status]").text()).toContain("this device is cut off")
    expect(section.get("[data-test=remote-pairing]").text()).toContain("Compare it here")
    expect(button(section, "close").exists()).toBe(true)
    const other = section.get('[data-elsewhere="cloudflare_fixed"]')
    expect(other.text()).toContain(outside)
    await button(other, "elsewhere").trigger("click")
    await flushPromises()
    expect(server.asked.at(-1)).toEqual(["elsewhere", outside])
    expect(window.location.hash).toBe("#elsewhere=t1")
    const go = vi.spyOn(toPairing, "go").mockImplementation(() => {})
    await button(section, "leave").trigger("click")
    await flushPromises()
    expect(server.asked.at(-1)).toEqual(["leave"])
    expect(go).toHaveBeenCalledOnce()
  })

  it("a paired device that closes its own way in is told that it is cut off", async () => {
    server.self = PHONE
    server.status = HERE_OPEN
    await show(DeviceRequest)
    const section = await show(RemoteSection)
    server.fail = new Error("Network Error")
    await button(section, "close").trigger("click")
    await flushPromises()
    expect(section.text()).toContain("This device is cut off now")
    expect(section.find("[data-test=remote-switch]").exists()).toBe(false)
    await poller.callback()
    await flushPromises()
    expect(section.text()).toContain("This device is cut off now")
    server.fail = null
    await poller.callback()
    await flushPromises()
    expect(section.text()).not.toContain("cut off now")
    expect(section.find("[data-test=remote-switch]").exists()).toBe(true)
  })

  it.each([
    ["at the computer", HERE, false],
    ["at the computer of a host with an admin token", HERE, true],
    ["on a paired device, to leave", PHONE, false],
  ])("an ordinary account %s, for its own phone", async (_, self, token) => {
    const auth = useAuthStore()
    auth.capabilitiesByHost = {
      _same_origin: { multi_user: { enabled: true }, admin_token: { enabled: token } },
    }
    auth.sameOriginUser = { id: 2, username: "tom", role: "user" }
    server.self = { ...self, can_manage: false }
    await show(DeviceRequest)
    expect(listed()).toBe(true)
  })

  it("an account that may not manage this KT only leaves", async () => {
    server.self = { ...PHONE, can_manage: false }
    await show(DeviceRequest)
    const section = await show(RemoteSection)
    expect(server.asked).toEqual([])
    expect(button(section, "leave").exists()).toBe(true)
    expect(button(section, "open").exists()).toBe(false)
  })

  it.each([
    ["another computer", { can_manage: false, at_computer: false, device: null }, false, false],
    ["an older server", "<!doctype html>", false, false],
    [
      "an account that needs the admin token",
      { ...HERE, can_manage: false, at_computer: true },
      true,
      false,
    ],
    ["an administrator elsewhere", { ...HERE, at_computer: false }, true, true],
    ["the computer", HERE, true, true],
  ])("%s", async (_, self, visible, follows) => {
    server.self = self
    await show(DeviceRequest)
    expect(listed()).toBe(visible)
    expect(poller.running).toBe(follows)
    expect(useRemoteAccessStore().relevant).toBe(visible)
  })
})

describe("a page of another website", () => {
  const SITE = "https://kt.example.com"
  const CODE = { text: "ABCD-EFGH", seconds_left: 300, link: null, qr: null, only_here: false }
  const withPages = (pages) => ({ ...CLOSED, pages: { ...CLOSED.pages, ...pages } })

  it("gets a code to type, and a link and picture only for an address", async () => {
    await show(DeviceRequest)
    const section = await show(RemoteSection)
    await section.get("[data-settings-fold]").trigger("click")
    server.status = withPages({ code: CODE })
    await button(section, "page-code").trigger("click")
    await flushPromises()
    expect(server.asked.at(-1)).toEqual(["newPageCode", "", window.location.origin])
    expect(section.get("[data-page-code]").text()).toBe("ABCD-EFGH")
    expect(section.get('[data-test="remote-pages"]').text()).toContain("5:00")
    expect(section.find("[data-page-qr]").exists()).toBe(false)

    const link = `${SITE}/#connect=x`
    const linked = { ...CODE, link, qr: { size: 29, path: "M2 2h1v1h-1z" } }
    server.status = withPages({ code: linked })
    await section.get("input[data-page-address]").setValue(` ${SITE} `)
    await section.get("form:has([data-page-address])").trigger("submit")
    await flushPromises()
    expect(server.asked.at(-1)).toEqual(["newPageCode", SITE, window.location.origin])
    expect(section.get("[data-page-link]").text()).toBe(link)
    expect(section.find("[data-page-qr]").exists()).toBe(true)

    // A link for this computer is no use to a camera.
    server.status = withPages({ code: { ...linked, only_here: true } })
    await poller.callback()
    await flushPromises()
    expect(section.find("[data-page-qr]").exists()).toBe(false)
    expect(section.find("[data-page-link]").exists()).toBe(true)
  })

  it("is named in the question, the list and the line about refusals", async () => {
    const used_at = Date.now() / 1000
    const refused = { name: "https://evil.example", count: 3, at: used_at }
    server.status = {
      ...withPages({ refused }),
      devices: [{ id: "p1", name: "Windows, Chrome", page: SITE, used_at, connected: true }],
      request: { ...REQUEST, page: SITE },
    }
    const dialog = await show(DeviceRequest)
    await vi.dynamicImportSettled()
    await flushPromises()
    expect(dialog.text()).toContain(SITE)
    expect(dialog.get("[data-number]").text()).toBe("4821")
    const section = await show(RemoteSection)
    // Put off, the question waits in the settings, with no address open.
    const { request } = server.status
    useRemoteAccessStore().postpone(request.id)
    await flushPromises()
    expect(dialog.find("[data-number]").exists()).toBe(false)
    expect(section.get('[data-test="remote-pages"]').text()).toContain(SITE)
    await button(section, "answer-page").trigger("click")
    await flushPromises()
    expect(dialog.find("[data-number]").exists()).toBe(true)
    expect(section.get('[data-device="p1"]').text()).toContain(`${SITE} (Windows, Chrome)`)
    const line = section.get("[data-page-refused]")
    expect(line.text()).toContain("https://evil.example")
    expect(line.text()).toContain("3")
    await button(section, "allow-pages").trigger("click")
    await flushPromises()
    expect(server.asked.at(-1)).toEqual(["setPublic", true, undefined])
  })
})
