import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

const server = vi.hoisted(() => ({ mine: null, asked: [] }))
vi.mock("@/features/settings/remote/api", () => {
  const act = (name, change) =>
    vi.fn(async (...args) => {
      server.asked.push([name, ...args])
      Object.assign(server.mine, change)
    })
  return {
    remoteAccessAPI: {},
    remoteAgentsAPI: {},
    ownPhoneAPI: {
      status: vi.fn(async () => ({ ...server.mine })),
      newCode: act("newCode", { code: CODE }),
      answer: act("answer", { request: null, code: null, devices: [PHONE] }),
      removeDevice: act("removeDevice", { devices: [] }),
    },
  }
})
const QR = vi.hoisted(() => ({ size: 29, path: "M2 2h1v1h-1z" }))
const CODE = vi.hoisted(() => ({
  text: "ABCD-EFGH",
  link: "https://kt.example/#pair=ABCDEFGH",
  qr: { size: 29, path: "M2 2h1v1h-1z" },
  seconds_left: 90,
}))
const PHONE = vi.hoisted(() => ({
  id: "d1",
  name: "iPhone, Safari",
  used_at: 1,
  connected: false,
}))

import OwnPhone from "./OwnPhone.vue"
import { useAuthStore } from "@/platform/hosts/auth"

const NOTHING = {
  address: null,
  here: null,
  code: null,
  code_voided: false,
  request: null,
  devices: [],
}
let page

async function show() {
  page = mount(OwnPhone)
  await flushPromises()
}
async function press(action) {
  await page.get(`[data-action="${action}"]`).trigger("click")
  await flushPromises()
}

beforeEach(() => {
  setActivePinia(createPinia())
  server.mine = { ...NOTHING }
  server.asked = []
})
afterEach(() => page.unmount())

it("lets one phone in by its number, and out again", async () => {
  server.mine.address = "https://kt.example"
  await show()
  expect(page.find("[data-qr]").exists()).toBe(false)
  await press("code")
  expect(page.find("[data-qr]").exists()).toBe(true)
  expect(page.get("[data-code]").text()).toBe(CODE.text)

  server.mine.request = { id: "r1", number: "4821", device: "iPhone, Safari", seconds_left: 90 }
  page.unmount()
  await show()
  expect(page.get("[data-number]").text()).toBe("4821")
  await press("allow")
  expect(server.asked.at(-1)).toEqual(["answer", "r1", true])
  expect(page.find("[data-number]").exists()).toBe(false)
  expect(page.get("[data-device=d1]").text()).toContain("iPhone")
  await press("remove")
  expect(page.find("[data-device]").exists()).toBe(false)
})

it("shows the address of the page while none is open, or says whom to ask", async () => {
  server.mine.here = { link: "http://192.168.1.5:8001", qr: QR }
  await show()
  expect(page.get("[data-link]").text()).toBe("http://192.168.1.5:8001")
  page.unmount()
  server.mine.here = null
  useAuthStore().capabilitiesByHost = { _same_origin: { contact: "Ann, room 4" } }
  await show()
  expect(page.get("[data-closed]").text()).toContain("Ann, room 4")
})
