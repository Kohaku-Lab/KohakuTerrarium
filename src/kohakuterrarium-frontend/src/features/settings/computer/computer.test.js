import { readFileSync } from "node:fs"

import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, onTestFinished, vi } from "vitest"

const api = vi.hoisted(() => ({
  request: vi.fn(),
  // What this user has seen of the lessons on the pages.
  get: async (url) => {
    if (url !== "/lessons") throw new Error("not here")
    return { data: { new: false, way: "", seen: [] } }
  },
}))
vi.mock("@/platform/api/api", () => ({ default: api }))
vi.mock("@/features/cluster/NodeScope.vue", () => ({
  default: {
    props: ["modelValue"],
    emits: ["update:modelValue"],
    template: "<i data-test=node />",
  },
}))

import { useLocaleStore } from "@/platform/i18n/locale"
import { loadLocale } from "@/platform/i18n/locales"
import "@/platform/i18n/settingsTexts"
import ComputerSection from "./ComputerSection.vue"

const place = (id, status, more = {}) => ({
  id,
  status,
  chosen: false,
  walled: true,
  installs: true,
  keeps: true,
  shared: false,
  reason: "",
  detail: "",
  size_mb: null,
  ...more,
})

const NO_BROWSER = {
  open: false,
  program: { status: "not_here", uses: "" },
  logins: { used: false, signing_in: false },
}

let server
let wrapper

/** A server with these places, which remembers every call as "METHOD path". */
function serve(known, desks = []) {
  server = { places: [], network: true, project_folder: true, known, desks }
  Object.assign(server, { calls: [], fail: null, licences: [] })
  api.request.mockImplementation(async ({ method, url, params, data }) => {
    if (url.startsWith("/settings/browser")) return { data: NO_BROWSER }
    const path = url.replace("/settings/computer", "")
    server.calls.push([method, path, params.node, data])
    if (server.fail && method !== "get") throw server.fail
    if (path === "/desks") return { data: [...server.desks] }
    if (path.endsWith("/licences")) return { data: server.licences }
    if (method === "put") Object.assign(server, data)
    if (method === "delete" && path.startsWith("/desks/")) server.desks.pop()
    if (path.endsWith("/set-up"))
      server.known.find((one) => path.includes(one.id)).status = "setting_up"
    const chosen = server.known.map((one) => ({ ...one, chosen: server.places.includes(one.id) }))
    return { data: { ...server, known: chosen } }
  })
}

async function open() {
  wrapper = mount(ComputerSection, {
    global: {
      stubs: {
        ElSwitch: {
          props: ["modelValue"],
          emits: ["change"],
          template:
            "<input type=checkbox :checked=modelValue @change=\"$emit('change', !modelValue)\" />",
        },
        ElDialog: { template: "<div><slot /><slot name=footer /></div>" },
        ElPopconfirm: {
          emits: ["confirm"],
          template:
            "<span class=confirm @click=\"$emit('confirm')\"><slot name=reference /></span>",
        },
      },
    },
  })
  await flushPromises()
  const row = (id) => wrapper.find(`[data-place='${id}']`)
  return { row, text: () => wrapper.text() }
}

const changes = () => server.calls.filter(([method]) => method !== "get")

beforeEach(() => {
  vi.useFakeTimers()
  setActivePinia(createPinia())
})
afterEach(() => {
  wrapper.unmount()
  vi.useRealTimers()
})

describe("ComputerSection", () => {
  it("turns places on and off, the first one chosen staying first", async () => {
    serve([place("linux.docker", "ready"), place("linux.wsl", "ready")])
    const { row } = await open()
    await row("linux.wsl").find("input").trigger("change")
    await flushPromises()
    await row("linux.docker").find("input").trigger("change")
    await flushPromises()
    expect(server.places).toEqual(["linux.wsl", "linux.docker"])
    await row("linux.wsl").find("input").trigger("change")
    await flushPromises()
    expect(server.places).toEqual(["linux.docker"])
    expect(row("linux.docker").find("input").element.checked).toBe(true)
  })

  it("tells what the second seat means before it is opened, and what Windows asks", async () => {
    const seat = place("windows.seat", "can_set_up", { reason: "seat_off", walled: false })
    serve([place("linux.docker", "ready"), seat])
    const { row } = await open()
    const text = () => row("windows.seat").text()
    expect(row("windows.seat").find("[data-test='seat-facts']").element.open).toBe(true)
    expect(text()).toContain("Experimental")
    expect(text()).toMatch(/not isolated.*Windows Home.*not the PIN.*restarted or shut down/)
    expect(row("windows.seat").find("[data-action='clear']").exists()).toBe(false)
    await row("windows.seat").find("[data-action='set-up']").trigger("click")
    await flushPromises()
    expect(server.places).toEqual(["windows.seat"])
    seat.detail = "asking for the password"
    await vi.advanceTimersByTimeAsync(2100)
    expect(text()).toContain("If Windows asks for your password")
    expect(text()).not.toContain("some minutes")
    const closed = "the question for the password was closed, or the password was wrong"
    Object.assign(seat, { status: "can_set_up", reason: "seat_closed", detail: closed })
    await vi.advanceTimersByTimeAsync(2100)
    expect(text()).toContain("the password question was closed")
    // it is switched on in Windows already, so it can be switched off
    expect(row("windows.seat").find("[data-action='clear']").exists()).toBe(true)
    const locked = "Windows does not let this account back into its seat, which is still signed in"
    await row("windows.seat").find("[data-action='set-up']").trigger("click")
    await flushPromises()
    Object.assign(seat, { status: "can_set_up", reason: "seat_closed", detail: locked })
    Object.assign(seat, { controls: { open: true, muted: false, cards: [] } })
    await vi.advanceTimersByTimeAsync(2100)
    expect(text()).toContain("Sign the seat out and open it anew")
    expect(row("windows.seat").find("[data-control='seat.sign-out']").exists()).toBe(true)
  })

  it("the open seat has its sound and its end, and names a program on the slower card", async () => {
    const card = { program: "blender.exe", card: "Slow 5", better: "Fast 9" }
    const controls = { open: true, muted: true, cards: [card] }
    serve([place("windows.seat", "ready", { walled: false, controls })])
    const { row } = await open()
    const seat = row("windows.seat")
    expect(seat.find("[data-test='seat-card']").text()).toMatch(/^blender runs on Slow 5; Fast 9/)
    const sound = seat.find("[data-control='seat.sound']")
    expect(sound.element.checked).toBe(false)
    await sound.trigger("change")
    await flushPromises()
    await seat.find("[data-test='seat-controls'] .confirm").trigger("click")
    await flushPromises()
    const path = "/places/windows.seat/control"
    expect(changes()).toEqual([
      ["post", path, undefined, { name: "muted", value: false }],
      ["post", path, undefined, { name: "open", value: false }],
    ])
  })

  it("a Mac asks for its two switches, leads to each, and notices when they are on", async () => {
    const id = "macos.background"
    const controls = { app: "Terminal", accessibility: true, screen: false }
    const mac = place(id, "can_set_up", { reason: "permissions_missing", walled: false, controls })
    serve([place("linux.docker", "ready"), mac])
    server.places = [id]
    const { row } = await open()
    const button = (name) => row(id).find(`[data-control="mac.allow:${name}"]`)
    expect(row(id).text()).toContain("allow this for Terminal")
    expect(button("accessibility").exists()).toBe(false)
    await button("screen").trigger("click")
    await flushPromises()
    const asked = ["post", `/places/${id}/control`, undefined, { name: "screen", value: true }]
    expect(changes()).toEqual([asked])
    // the user turns the switch in System Settings, nobody touches the page
    Object.assign(mac, { status: "ready", reason: "", controls: { ...controls, screen: true } })
    await vi.advanceTimersByTimeAsync(4100)
    expect(row(id).find("[data-test='mac-permissions']").exists()).toBe(false)
  })

  it("the programs of a Mac are not offered on another system", async () => {
    const mac = place("macos.background", "not_here", { reason: "not_macos", walled: false })
    serve([place("linux.docker", "ready"), mac])
    const { row } = await open()
    expect(row("linux.docker").exists()).toBe(true)
    expect(row("macos.background").exists()).toBe(false)
  })

  it("setting up chooses the place, and is followed until it is ready", async () => {
    const wsl = place("linux.wsl", "can_set_up", { reason: "system_missing", size_mb: 2500 })
    serve([place("linux.docker", "not_here", { reason: "docker_missing" }), wsl])
    const { row } = await open()
    expect(row("linux.docker").text()).toContain("Docker is not installed")
    expect(row("linux.docker").find("input").exists()).toBe(false)
    expect(row("linux.wsl").text()).toContain("about 2.5 GB")
    await row("linux.wsl").find("[data-action='set-up']").trigger("click")
    await flushPromises()
    expect(server.places).toEqual(["linux.wsl"])
    expect(row("linux.wsl").text()).toContain("Being set up")
    Object.assign(wsl, { status: "ready", reason: "" })
    await vi.advanceTimersByTimeAsync(2100)
    expect(row("linux.wsl").text()).not.toContain("Being set up")
    const asked = server.calls.length
    await vi.advanceTimersByTimeAsync(10_000)
    expect(server.calls.length).toBe(asked)
  })

  it.each(["", " (wsl --install: 0x80072ee7)"])(
    "where WSL is missing it says what to do in the language of the page%s",
    async (why) => {
      const said = readFileSync("../kohakuterrarium/computer/linux/wsl/place.py", "utf-8")
      const [, sentence] = /^NOT_INSTALLED = \(\n([^)]+)\n\)/m.exec(said.replaceAll("\r", ""))
      const detail =
        sentence
          .match(/"[^"]+"/g)
          .map(JSON.parse)
          .join("") + why
      serve([place("linux.wsl", "can_set_up", { reason: "wsl_not_installed", detail })])
      await loadLocale("zh-TW")
      const locale = useLocaleStore()
      onTestFinished(() => locale.setLocale("en"))
      locale.setLocale("zh-TW")
      const { row } = await open()
      expect(row("linux.wsl").text()).toContain(`再回來按一次安裝。${why}`)
      expect(row("linux.wsl").text()).not.toContain("not installed")
    },
  )

  it("a place that works offers what is newer, and that does not choose it", async () => {
    const docker = place("linux.docker", "ready", { reason: "image_older", size_mb: 2100 })
    const windows = place("windows.background", "ready", {
      reason: "words_missing",
      detail: "no network",
    })
    serve([docker, windows, place("linux.wsl", "ready")])
    const { row } = await open()
    expect(row("linux.docker").text()).toContain("about 2.1 GB")
    expect(row("linux.docker").find("input").exists()).toBe(true)
    expect(row("windows.background").text()).toContain("It works")
    expect(row("windows.background").text()).toContain("no network")
    expect(row("linux.wsl").find("[data-action='set-up-again']").exists()).toBe(false)
    await row("windows.background").find("[data-action='set-up-again']").trigger("click")
    await flushPromises()
    expect(changes()).toEqual([
      ["post", "/places/windows.background/set-up", undefined, { accepted: [] }],
    ])
    expect(row("windows.background").text()).toContain("Being set up")
  })

  it("where a program of Microsoft is missing it links to it, and offers nothing that would not help", async () => {
    const detail = "https://aka.ms/vc14/vc_redist.x64.exe"
    serve([place("windows.background", "ready", { reason: "runtime_missing", detail })])
    const { row } = await open()
    const shown = row("windows.background")
    expect(shown.find("a").attributes("href")).toBe(detail)
    expect(shown.find("[data-action='set-up-again']").exists()).toBe(false)
    expect(shown.find("input").exists()).toBe(true)
  })

  it("shows a licence first, and does nothing until the user accepts it", async () => {
    serve([
      place("linux.docker", "ready"),
      place("android", "can_set_up", { reason: "sdk_missing", size_mb: 6900, licensed: true }),
    ])
    server.licences = [{ id: "sdk", text: "1. One\n\n2. Two", fingerprint: "f1" }]
    const { row } = await open()
    const page = () => wrapper.findComponent({ name: "LicenceDialog" })
    await row("android").find("[data-action='set-up']").trigger("click")
    await flushPromises()
    expect(page().text()).toContain("1. One")
    expect(page().text()).toContain("2. Two")
    await page().find("[data-action='refuse-licence']").trigger("click")
    expect(page().exists()).toBe(false)
    expect(changes()).toEqual([])

    await row("android").find("[data-action='set-up']").trigger("click")
    await flushPromises()
    await page().find("[data-action='accept-licence']").trigger("click")
    await flushPromises()
    expect(changes()).toEqual([
      ["put", "", undefined, { places: ["android"] }],
      ["post", "/places/android/set-up", undefined, { accepted: ["f1"] }],
    ])
    expect(page().exists()).toBe(false)
  })

  it("says so when the licence cannot be fetched, and sets nothing up", async () => {
    serve([place("linux.docker", "ready"), place("android", "can_set_up", { licensed: true })])
    const answer = api.request.getMockImplementation()
    api.request.mockImplementation(async (ask) => {
      if (!ask.url.endsWith("/licences")) return answer(ask)
      throw Object.assign(new Error("x"), { response: { data: { detail: "no network" } } })
    })
    const { row, text } = await open()
    await row("android").find("[data-action='set-up']").trigger("click")
    await flushPromises()
    expect(text()).toContain("no network")
    expect(changes()).toEqual([])
    expect(row("android").find("[data-action='set-up']").element.disabled).toBe(false)
  })

  it("says why setting up failed and what an open place means", async () => {
    const detail = "no space left on device"
    serve([
      place("linux.docker", "can_set_up", { reason: "image_missing", detail }),
      place("linux.direct", "ready", { walled: false, installs: false }),
    ])
    const { row } = await open()
    expect(row("linux.docker").find("[data-row-status]").classes()).toContain("text-coral-shadow")
    expect(row("linux.docker").text()).toContain(detail)
    expect(row("linux.direct").text()).toContain("can reach your files")
    expect(row("linux.direct").find("[data-action='clear']").exists()).toBe(false)
  })

  it("calls it setting up again only where something was set up", async () => {
    const more = { reason: "reader_missing", size_mb: 90 }
    serve([
      place("linux.direct", "ready", { ...more, installs: false }),
      place("linux.docker", "ready", { ...more, reason: "image_older" }),
    ])
    const { row } = await open()
    const button = (id) => row(id).find("[data-action='set-up-again']").text()
    expect([button("linux.direct"), button("linux.docker")]).toEqual(["Set up", "Set up again"])
    expect(row("linux.direct").text()).toContain("about 0.1 GB")
  })

  it("says that a place which exists once is used by one creature at a time", async () => {
    serve([
      place("linux.docker", "ready"),
      place("windows.seat", "ready", { shared: true }),
      place("windows.background", "ready", { shared: true, walled: false }),
    ])
    const { row } = await open()
    expect(row("linux.docker").text()).not.toContain("One creature at a time")
    expect(row("windows.seat").text()).toContain("One creature at a time")
    expect(row("windows.seat").find("[data-row-status]").classes()).not.toContain("text-amber")
    expect(row("windows.background").text()).toMatch(/One creature at a time.*can reach your files/)
    // its programs can be deleted, and the user's files are not what is asked about
    expect(row("windows.background").find("[data-action='clear']").exists()).toBe(true)
  })

  it("tells the stage in the language of the page, and an unknown one as it came", async () => {
    const android = place("android", "setting_up", {
      detail: "downloading emulator, 12 of 456 MB",
    })
    serve([place("linux.docker", "setting_up", { detail: "step 3 of 9" }), android])
    const { row } = await open()
    expect(row("linux.docker").text()).toContain("Step 3 of 9.")
    expect(row("android").text()).toContain("Downloading emulator: 12 of 456 MB.")
    android.detail = "downloading what reads the words, 27 of 55 MB"
    await vi.advanceTimersByTimeAsync(2100)
    expect(row("android").text()).toContain(
      "Downloading the component that reads text: 27 of 55 MB.",
    )
    android.detail = "polishing the glass"
    await vi.advanceTimersByTimeAsync(2100)
    expect(row("android").text()).toContain("polishing the glass")
  })

  it("lists the desktops that are kept, whose session may be gone, and deletes one", async () => {
    const desk = { place: "linux.docker", creature: "alice", running: false, size_bytes: 2_500_000 }
    serve(
      [place("linux.docker", "ready")],
      [
        { ...desk, id: "d1", session: "s1", about: "Draw a cat" },
        { ...desk, id: "d2", session: "s2", about: "", running: true },
      ],
    )
    const { text } = await open()
    expect(text()).toContain("Draw a cat")
    expect(text()).toContain("session s2")
    await wrapper.find("[data-desk='d2'] .confirm").trigger("click")
    await flushPromises()
    expect(changes()).toEqual([["delete", "/desks/linux.docker/d2", undefined, undefined]])
    expect(wrapper.find("[data-desk='d2']").exists()).toBe(false)
  })

  it("asks the machine that is picked, and keeps what is shown when a change fails", async () => {
    serve([place("linux.docker", "ready")])
    const { row, text } = await open()
    wrapper.findComponent("[data-test='node']").vm.$emit("update:modelValue", "w1")
    await flushPromises()
    server.fail = Object.assign(new Error("x"), {
      response: { data: { detail: "the machine is away" } },
    })
    await row("linux.docker").find("input").trigger("change")
    await flushPromises()
    expect(changes().at(-1)).toEqual(["put", "", "w1", { places: ["linux.docker"] }])
    expect(text()).toContain("the machine is away")
    expect(row("linux.docker").find("input").element.checked).toBe(false)
  })
})
