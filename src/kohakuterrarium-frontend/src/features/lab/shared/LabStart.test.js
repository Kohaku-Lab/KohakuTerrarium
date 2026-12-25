import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { ownerView } from "@/features/setup/testing"

const api = vi.hoisted(() => ({ view: vi.fn(), dismiss: vi.fn(async () => {}) }))
vi.mock("@/state/setup/setupApi", () => ({ setupAPI: api }))
vi.mock("@/features/setup/screen/SetupScreen.vue", () => ({
  __esModule: true,
  default: { template: "<div data-test='setup-screen' />" },
}))

import ConnectLine from "@/features/setup/ConnectLine.vue"
import LabStart from "./LabStart.vue"
import { setup } from "@/state/setup/state"
import { activeSection } from "@/state/settings/settingsNav"

const has = (start, name) => start.find(`[data-test="${name}"]`).exists()

async function open(answer) {
  if (answer instanceof Error) api.view.mockRejectedValue(answer)
  else api.view.mockResolvedValue(answer)
  const start = mount(LabStart, { props: { starts: [{ configPath: "/c", label: "c" }] } })
  const before = has(start, "lab-empty")
  await flushPromises()
  await vi.dynamicImportSettled()
  await flushPromises()
  return { start, before }
}

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
  Object.assign(setup, { view: null, failed: false })
})

describe("LabStart", () => {
  it("shows setup until the first session has answered, and nothing before the host said so", async () => {
    const { start, before } = await open(ownerView())
    expect(before).toBe(false)
    expect(has(start, "setup-screen")).toBe(true)
    setup.view = ownerView({ needed: false, connected: true })
    await flushPromises()
    expect(has(start, "setup-screen")).toBe(true)
    setup.view = ownerView({ needed: false, fresh: false, connected: true })
    await flushPromises()
    expect([has(start, "lab-empty"), has(start, "lab-setup")]).toEqual([true, false])
  })

  it("draws the start button at once where setup was over before", async () => {
    const over = ownerView({ needed: false, fresh: false, connected: true })
    await open(over)
    setup.view = null
    expect((await open(over)).before).toBe(true)
  })

  it("keeps a way to a model after setup was put off", async () => {
    const { start } = await open(ownerView({ needed: false, fresh: false }))
    expect(start.get('[data-test="lab-setup"]').classes()).toContain("bg-iolite")
    expect(start.get('[data-test="lab-hero-new"]').classes()).not.toContain("bg-iolite")
    await start.get('[data-test="lab-setup"]').trigger("click")
    expect(activeSection.value).toBe("providers")
  })

  it("stays usable with a server that knows no setup", async () => {
    const { start } = await open(new Error("404"))
    expect([has(start, "lab-empty"), has(start, "lab-setup")]).toEqual([true, false])
    await start.get('[data-test="lab-quick-c"]').trigger("click")
    expect(start.emitted("new")).toEqual([[{ configPath: "/c", label: "c" }]])
  })
})

describe("ConnectLine", () => {
  it("offers a model while sessions run, until one is connected or it is put off", async () => {
    api.view.mockResolvedValue(ownerView())
    const line = mount(ConnectLine)
    await flushPromises()
    expect(has(line, "connect-line-go")).toBe(true)
    for (const other of [
      { connected: true },
      { audience: "guest" },
      { needed: false, fresh: false },
    ]) {
      setup.view = ownerView(other)
      await flushPromises()
      expect(has(line, "connect-line")).toBe(false)
    }
    setup.view = ownerView()
    await flushPromises()
    api.view.mockResolvedValue(ownerView({ needed: false, fresh: false }))
    await line.get('[data-test="connect-line-later"]').trigger("click")
    await flushPromises()
    expect(api.dismiss).toHaveBeenCalledOnce()
    expect(has(line, "connect-line")).toBe(false)
  })
})
