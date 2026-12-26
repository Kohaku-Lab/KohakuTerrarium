import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

const server = vi.hoisted(() => ({ joining: null, token: "code" }))
vi.mock("@/features/settings/lab/joining/api", () => ({
  joiningAPI: {
    read: async () => server.joining,
    token: async () => {
      if (!server.token) throw new Error("403")
      return server.token
    },
  },
}))

import MemberRow from "./MemberRow.vue"
import PermitRows from "./PermitRows.vue"
import PlaceRow from "./PlaceRow.vue"
import TagRow from "./TagRow.vue"
import { useClusterStore } from "@/state/machines/cluster"

const OPEN = { state: "open", address: "ws://192.168.1.5:8100", port: 8100 }
let page
let app

/** The app of a phone that shows the page of a computer, as `AtHand.java` answers. */
function phone({ nfc = "on" } = {}) {
  app = { member: { name: "Pixel 8" }, asked: [] }
  const answers = {
    can: () => ({ nfc, member: true }),
    member: () => app.member,
    memberOn: ({ name }) => {
      app.member = { of: window.location.origin, name, state: "starting" }
    },
    memberOff: () => {
      app.member = { name: "Pixel 8" }
    },
  }
  window.KohakuBridge = {
    place: () => JSON.stringify({ phone: "http://127.0.0.1:8001", name: "Study" }),
    hand: (what, json) => {
      const values = JSON.parse(json)
      if (!["can", "member"].includes(what)) app.asked.push([what, values])
      return JSON.stringify(answers[what]?.(values) || {})
    },
  }
}

async function show(component) {
  page = mount(component)
  await flushPromises()
}

const tell = async (detail, what = "tag") => {
  window.dispatchEvent(new CustomEvent("kt-hand", { detail: { what, detail } }))
  await flushPromises()
}

beforeEach(() => {
  setActivePinia(createPinia())
  Object.assign(server, { joining: OPEN, token: "code" })
  phone()
})
afterEach(() => {
  page?.unmount()
  delete window.KohakuBridge
})

const flip = async () => {
  await page.get('[data-test="phone-member-switch"]').trigger("change")
  await flushPromises()
}

it("makes the phone a machine under a name nobody has, and ends it", async () => {
  await show(MemberRow)
  useClusterStore().$patch({ sites: [{ nodeId: "Pixel-8" }] })
  await flip()
  expect(app.asked).toEqual([
    [
      "memberOn",
      { host: "ws://192.168.1.5:8100", token: "code", name: "Pixel-8-2", called: "Study" },
    ],
  ])
  await flip()
  expect(app.asked.at(-1)[0]).toBe("memberOff")
})

it.each([
  ["lets nobody in", { state: "closed", address: null }],
  ["lets in only what runs on itself", { ...OPEN, address: "ws://127.0.0.1:8100" }],
])("leads to the switch of a computer that %s", async (_why, joining) => {
  server.joining = joining
  await show(MemberRow)
  expect(page.find('[data-test="phone-member-door"]').exists()).toBe(true)
  expect(page.find('[data-test="phone-member-switch"]').exists()).toBe(false)
})

it("begins nothing without the pass code", async () => {
  server.token = ""
  await show(MemberRow)
  await flip()
  expect(app.asked).toEqual([])
  expect(page.find("[data-row-status]").exists()).toBe(true)
})

it("listens for a tag until one is written, also after one that went too soon", async () => {
  await show(TagRow)
  await page
    .get('[data-test="phone-tag-name"] input, input[data-test="phone-tag-name"]')
    .setValue(" Desk ")
  const button = page.get('[data-test="phone-tag-write"]')
  await button.trigger("click")
  expect(app.asked).toEqual([["tagWrite", { name: "Desk", opens: "" }]])
  await tell({ became: "again" })
  await tell({ became: "written" })
  page.unmount()
  page = null
  expect(app.asked).toHaveLength(1)
})

it("stops to listen when the page is left", async () => {
  await show(TagRow)
  await page
    .get('[data-test="phone-tag-name"] input, input[data-test="phone-tag-name"]')
    .setValue("Desk")
  await page.get('[data-test="phone-tag-write"]').trigger("click")
  page.unmount()
  page = null
  expect(app.asked.at(-1)[0]).toBe("tagEnd")
})

it("shows what Android allows, also after the user changed it there, and only on the KT of the phone", async () => {
  let allowed = { notifications: true, camera: false, microphone: false, location: false }
  const place = { phone: window.location.origin }
  window.KohakuBridge = {
    place: () => JSON.stringify(place),
    hand: (what) => JSON.stringify(what === "permits" ? allowed : {}),
  }
  await show(PermitRows)
  const granted = (what) => page.find(`[data-test=phone-permit-${what}]`).attributes("data-granted")
  expect([granted("notifications"), granted("microphone")]).toEqual(["true", "false"])
  allowed = { ...allowed, microphone: true }
  window.dispatchEvent(new Event("focus"))
  await flushPromises()
  expect(granted("microphone")).toBe("true")
  page.unmount()
  place.phone = "http://127.0.0.1:9"
  await show(PermitRows)
  expect(page.find("[data-test=phone-permits]").exists()).toBe(false)
})

it("names the place where the phone is, and leads to Android while that does not allow it", async () => {
  let kept = { places: [], trouble: "no" }
  const asked = []
  window.KohakuBridge = {
    place: () => "{}",
    hand: (what, json) => {
      if (what.startsWith("place") && what !== "places") asked.push([what, JSON.parse(json)])
      if (what === "placeDrop") kept = { places: [], trouble: "" }
      return JSON.stringify({ can: { places: true }, places: kept }[what] || {})
    },
  }
  await show(PlaceRow)
  const has = (name) => page.find(`[data-test="${name}"]`).exists()
  // Before there is a place, that nothing is allowed yet is no trouble.
  expect(has("phone-place-allow")).toBe(false)
  await page
    .get('[data-test="phone-place-name"] input, input[data-test="phone-place-name"]')
    .setValue(" Home ")
  await page.get('[data-test="phone-place-circle"] select').setValue("500")
  await page.get('[data-test="phone-place-add"]').trigger("click")
  await tell({ became: "always" }, "place")
  expect(has("phone-place-allow")).toBe(true)
  await page.get('[data-test="phone-place-add"]').trigger("click")
  kept = { places: [{ name: "Home", meters: 500 }], trouble: "" }
  await tell({ became: "kept" }, "place")
  expect(has("phone-place-allow")).toBe(false)
  expect(page.findAll('[data-test="phone-place-one"]')).toHaveLength(1)
  await page.get('[data-test="phone-place-remove"]').trigger("click")
  expect(has("phone-place-one")).toBe(false)
  expect(asked).toEqual([
    ["placeAdd", { name: "Home", meters: 500 }],
    ["placeAdd", { name: "Home", meters: 500 }],
    ["placeDrop", { name: "Home" }],
  ])
})
