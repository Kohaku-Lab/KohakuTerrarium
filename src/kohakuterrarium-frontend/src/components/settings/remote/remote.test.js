/** The switch, the question about a device, and a paired device's own view, over a fake server. */

import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

const server = vi.hoisted(() => ({ self: null, status: null, asked: [], fail: null }))

vi.mock("@/utils/remote/api", () => {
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
      answer: act("answer"),
      removeDevice: act("removeDevice"),
      leave: act("leave"),
    },
  }
})
const poller = vi.hoisted(() => ({ callback: null, running: false }))
vi.mock("@/utils/serverChanges/poller", () => ({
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
import {
  registerBuiltinSettingsSections,
  visibleSettingsSections,
} from "@/stores/settingsSectionRegistry"
import { useRemoteAccessStore } from "@/stores/remoteAccess"
import { toPairing } from "@/utils/remote/refusals"

const HERE = { can_manage: true, at_computer: true, device: null }
const PHONE = { can_manage: false, at_computer: false, device: { id: "d1", name: "iPad, Safari" } }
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
const REQUEST = { id: "r1", number: "4821", device: "iPhone, Safari", seconds_left: 100 }

const stubs = {
  "el-input": {
    props: ["modelValue"],
    emits: ["update:modelValue"],
    template:
      '<input :value="modelValue" @input="$emit(`update:modelValue`, $event.target.value)" />',
  },
  "el-dialog": {
    props: ["modelValue", "title"],
    template: '<div v-if="modelValue"><h1>{{ title }}</h1><slot /><slot name="footer" /></div>',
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
    server.status = OPEN
    await button(section, "open").trigger("click")
    await flushPromises()
    expect(server.asked).toContainEqual(["open", "home"])
    expect(section.get("[data-qr] path").attributes("d")).toBe(OPEN.code.qr.path)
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
    expect(server.asked.at(-1)).toEqual(["close"])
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

  it("says why it is closed or cannot open", async () => {
    server.status = { ...CLOSED, way: "home", reason: "not_protected" }
    await show(DeviceRequest)
    const section = await show(RemoteSection)
    expect(section.get("[data-row-status]").classes()).toContain("text-coral")
    server.status = { ...CLOSED, ways: [{ id: "home", missing: "no_network" }] }
    await poller.callback()
    await flushPromises()
    expect(section.get("[data-row-status]").text()).toContain("network")
    expect(button(section, "open").attributes("disabled")).toBeDefined()
  })

  it("downloads the program of a way only after asking, and shows how it goes", async () => {
    const missing = { name: "cloudflared 1", source: "github.com/x", size: 56e6, done: null }
    const way = { id: "cloudflare_quick", experimental: true, missing: "program_missing" }
    const having = (download) => ({ ...CLOSED, ways: [{ ...way, download }] })
    server.status = having({ ...missing, reason: null })
    await show(DeviceRequest)
    const section = await show(RemoteSection)
    expect(section.find("[data-experimental]").exists()).toBe(true)
    expect(button(section, "open").exists()).toBe(false)

    ElMessageBox.confirm.mockRejectedValueOnce("cancel")
    await button(section, "download").trigger("click")
    await flushPromises()
    expect(ElMessageBox.confirm.mock.lastCall[0]).toContain("github.com/x")
    expect(ElMessageBox.confirm.mock.lastCall[0]).toContain("56 MB")
    expect(server.asked.some(([name]) => name === "download")).toBe(false)

    server.status = having({ ...missing, done: 14e6, reason: null })
    await button(section, "download").trigger("click")
    await flushPromises()
    expect(server.asked).toContainEqual(["download", "cloudflare_quick"])
    expect(section.get("[data-row-status]").text()).toContain("14 of 56 MB")
    expect(button(section, "download").attributes("disabled")).toBeDefined()

    server.status = having({ ...missing, reason: "fingerprint_wrong" })
    await poller.callback()
    await flushPromises()
    expect(section.get("[data-row-status]").classes()).toContain("text-coral")
    server.status = { ...CLOSED, ways: [{ ...way, missing: null, download: null }] }
    await poller.callback()
    await flushPromises()
    await button(section, "open").trigger("click")
    expect(server.asked.at(-1)).toEqual(["open", "cloudflare_quick"])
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

    ElMessageBox.confirm.mockRejectedValueOnce("cancel")
    await button(section, "forget").trigger("click")
    await flushPromises()
    expect(server.asked.some(([name]) => name === "forgetSetup")).toBe(false)
    await button(section, "forget").trigger("click")
    await flushPromises()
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
    expect(key.attributes("type")).toBe("password")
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
    server.status = { ...CLOSED, ways: [{ ...way, missing: "ngrok_missing", setup: null }] }
    await poller.callback()
    await flushPromises()
    expect(section.get("[data-row-status]").text()).toContain("ngrok.com/download")
    expect(button(section, "open").attributes("disabled")).toBeDefined()
  })

  it("lists devices and removes one after asking", async () => {
    const used_at = Date.now() / 1000 - 7200
    const devices = [
      { id: "d1", name: "iPad, Safari", used_at, connected: false },
      { id: "d2", name: "", used_at, connected: true },
    ]
    server.status = { ...CLOSED, devices }
    await show(DeviceRequest)
    const section = await show(RemoteSection)
    expect(section.get('[data-device="d1"]').text()).toContain("2 hr. ago")
    expect(section.get('[data-device="d2"]').text()).toContain("Unknown device")
    server.status = CLOSED
    await section.get('[data-device="d1"] button').trigger("click")
    await flushPromises()
    expect(server.asked).toContainEqual(["removeDevice", "d1"])
    expect(section.find("[data-device]").exists()).toBe(false)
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

  it("a paired device sees itself, never the switch, and can leave", async () => {
    server.self = PHONE
    await show(DeviceRequest)
    expect(poller.running).toBe(false)
    expect(server.asked).toEqual([])
    expect(listed()).toBe(true)
    const section = await show(RemoteSection)
    expect(section.text()).toContain("iPad, Safari")
    expect(button(section, "open").exists()).toBe(false)
    const go = vi.spyOn(toPairing, "go").mockImplementation(() => {})
    await button(section, "leave").trigger("click")
    await flushPromises()
    expect(server.asked).toEqual([["leave"]])
    expect(go).toHaveBeenCalledOnce()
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
    ["the computer", HERE, true, true],
  ])("%s", async (_, self, visible, follows) => {
    server.self = self
    await show(DeviceRequest)
    expect(listed()).toBe(visible)
    expect(poller.running).toBe(follows)
    expect(useRemoteAccessStore().relevant).toBe(visible)
  })
})
