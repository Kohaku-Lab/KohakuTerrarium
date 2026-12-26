import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

const api = vi.hoisted(() => ({ request: vi.fn() }))
vi.mock("@/platform/api/api", () => ({ default: api }))

const sockets = vi.hoisted(() => [])
vi.mock("@/platform/ws/wsUrl", () => ({
  openSocket: (path) => {
    const socket = { path, close: () => (socket.closed = true) }
    sockets.push(socket)
    return socket
  },
}))

import "@/platform/i18n/settingsTexts"
import BrowserGroup from "./BrowserGroup.vue"

const MISSING = {
  status: "can_set_up",
  uses: "",
  chromium: false,
  fetched: false,
  newer: false,
  small_mb: 40,
  chromium_mb: 372,
  stage: "",
  fault: "",
  lacks: "",
}
const READY = { status: "ready", uses: "chromium", chromium: true, small_mb: 0, chromium_mb: 0 }

let state
let wrapper

/** A server whose state the test moves on, and which does what a button asks. */
function serve(program) {
  state = {
    open: false,
    program: { ...MISSING, ...program },
    logins: { used: false, signing_in: false, window: true },
  }
  const act = {
    "put ": (data) => (state.open = data.open),
    "put /program": (data) =>
      Object.assign(state.logins, { program: data.program, elsewhere: ["chrome"] }),
    "post /set-up": () =>
      Object.assign(state.program, { status: "setting_up", stage: "", fault: "" }),
    "post /sign-in": () => Object.assign(state.logins, { used: true, signing_in: true }),
    "delete /sign-in": () => (state.logins.signing_in = false),
    "delete /logins": () => (state.logins.used = false),
    "delete /program": () => Object.assign(state.program, MISSING),
  }
  api.request.mockImplementation(async ({ method, url, data }) => {
    act[`${method} ${url.replace("/settings/browser", "")}`]?.(data)
    return { data: structuredClone(state) }
  })
}

async function open() {
  wrapper = mount(BrowserGroup, {
    props: { node: "_host" },
    global: {
      stubs: {
        ElOption: true,
        ElSelect: {
          props: ["modelValue"],
          emits: ["change"],
          template: "<b data-select @click=\"$emit('change', 'msedge')\">{{ modelValue }}</b>",
        },
        ElSwitch: { props: ["modelValue"], template: "<b data-switch>{{ modelValue }}</b>" },
        ElPopconfirm: {
          emits: ["confirm"],
          template:
            "<span><slot name=reference /><i data-yes @click=\"$emit('confirm')\" /></span>",
        },
      },
    },
  })
  await flushPromises()
}

const press = async (action) => {
  await wrapper.find(`[data-action='${action}']`).trigger("click")
  await flushPromises()
}
const actions = () => wrapper.findAll("[data-action]").map((one) => one.attributes("data-action"))
const moved = async () => {
  await vi.advanceTimersByTimeAsync(2000)
  await flushPromises()
}

beforeEach(() => {
  setActivePinia(createPinia())
  vi.useFakeTimers()
})
afterEach(() => {
  wrapper.unmount()
  vi.useRealTimers()
})

describe("the browser in the settings", () => {
  it("shows the browser on the page to sign in, and lets go of it afterwards", async () => {
    serve(READY)
    await open()
    const shown = () => sockets.filter((one) => one.path !== "/ws/changes")
    expect(shown()).toHaveLength(0)
    await press("sign-in-here")
    expect(shown().map((one) => one.path)).toEqual(["/ws/settings/browser/sign-in"])
    expect(wrapper.find("[data-test='sign-in-here']").exists()).toBe(true)
    // the last login is still seen through when the user is done
    Object.assign(state.logins, { signing_in_here: true, signed_in_to: ["github.com"] })
    await press("signed-in-here")
    Object.assign(state.logins, {
      signing_in_here: false,
      signed_in_to: ["github.com", "shop.test"],
    })
    await moved()
    expect(wrapper.find("[data-test='browser-logins']").text()).toContain("github.com, shop.test")
    expect(shown()[0].closed).toBe(true)
    expect(actions()).toContain("sign-in-here")
  })

  it("is fetched with one press, goes on after a break, signs in and forgets", async () => {
    serve()
    await open()
    expect(actions()).toEqual(["chromium"])

    // getting it means that creatures shall use it
    await press("chromium")
    expect(wrapper.find("[data-switch]").text()).toBe("true")
    state.program.stage = "downloading Chromium, 200 of 332 MB"
    await moved()
    expect(wrapper.text()).toContain("200")
    expect(actions()).toEqual([])

    Object.assign(state.program, { status: "can_set_up", fault: "the line broke" })
    await moved()
    expect(wrapper.text()).toContain("the line broke")
    expect(actions()).toEqual(["go-on"])
    await press("go-on")

    Object.assign(state.program, READY, { fetched: true })
    await moved()
    expect(actions()).toEqual(["remove", "sign-in", "sign-in-here"])

    // the window is closed by the user, on that computer: the page notices it
    await press("sign-in")
    expect(actions()).toEqual(["remove", "empty", "signed-in"])
    state.logins.signing_in = false
    await moved()
    expect(actions()).toEqual(["remove", "empty", "sign-in", "sign-in-here"])

    // only forgetting the logins asks first
    await press("empty")
    expect(state.logins.used).toBe(true)
    await wrapper.find("[data-yes]").trigger("click")
    await flushPromises()
    expect(actions()).toEqual(["remove", "sign-in", "sign-in-here"])
  })

  it("says that logins stay behind in the browser that is not taken any more", async () => {
    serve({ ...READY, uses: "chrome", chromium: false, there: ["chrome", "msedge"] })
    Object.assign(state.logins, { program: "chrome", used: true, elsewhere: [] })
    await open()
    const logins = () => wrapper.find("[data-test='browser-logins']").text()
    expect(logins()).not.toContain("Google Chrome")

    await wrapper.find("[data-select]").trigger("click")
    await flushPromises()
    expect(wrapper.find("[data-select]").text()).toBe("msedge")
    expect(logins()).toContain("Google Chrome")
    expect(logins()).toContain("Microsoft Edge")
  })

  it("says that the user's own Edge does not open where the system takes both for one app", async () => {
    const said = () => wrapper.find("[data-test='browser-program']").text()
    const alone = async (more) => {
      serve({ ...READY, uses: "msedge", chromium: false, there: ["msedge"], ...more })
      await open()
      return said()
    }
    const plain = await alone({ one_app: false })
    const clashing = await alone({ one_app: true })
    expect(clashing.length).toBeGreaterThan(plain.length)
    expect(clashing).toContain("Microsoft Edge")
    expect(await alone({ uses: "chromium", chromium: true, one_app: true })).toBe(
      await alone({ uses: "chromium", chromium: true, one_app: false }),
    )
  })

  it.each([
    [{ uses: "msedge" }, ["set-up", "chromium"]],
    [{ uses: "chrome", status: "ready", small_mb: 0 }, ["chromium", "sign-in", "sign-in-here"]],
    [{ ...READY, newer: true }, ["newer", "sign-in", "sign-in-here"]],
    [{ uses: "msedge", one_app: true }, ["chromium", "set-up"]],
    [{ status: "not_here" }, []],
  ])("offers what the computer lacks: %j", async (program, offered) => {
    serve(program)
    await open()
    expect(actions()).toEqual(offered)
  })
})
