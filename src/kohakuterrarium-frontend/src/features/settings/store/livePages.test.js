/** Pages of settings that somebody else changed, a Gem for example, while they are open. */

import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { expect, it, vi } from "vitest"

const server = vi.hoisted(() => ({ number: 1 }))
const watched = vi.hoisted(() => [])
vi.mock("@/platform/ws/serverChanges/feed", () => ({
  watchKind(kind, watcher) {
    const one = { kind, watcher }
    watched.push(one)
    return () => watched.splice(watched.indexOf(one), 1)
  },
}))
vi.mock("@/platform/api/api", async (original) => ({
  ...(await original()),
  settingsAPI: {
    getNode: async () => ({ can_separate: true, process: ["", "same", "separate"][server.number] }),
    getLogs: async () => ({ keep_days: 9 }),
  },
  configAPI: { getDiagnostics: () => Promise.reject(new Error("none")) },
  packagesAPI: { list: async () => [], look: async () => false },
}))
vi.mock("@/features/drives/store/driveSettingsApi", () => ({
  driveSettingsAPI: {
    status: async () => ({ registrations: [] }),
    getConfig: async () => ({
      settings: {
        schema_version: 1,
        registrations: {},
        runtime: { enabled: true, retry: {}, dispatcher_concurrency: server.number },
      },
      revision: `r${server.number}`,
    }),
    runtimeStatus: async () => ({}),
  },
}))
vi.mock("@/features/update/appUpdateApi", () => ({
  appUpdateAPI: {
    getState: async () => ({
      launcher_install: true,
      platform: "linux-x64",
      settings: { channel: ["", "stable", "beta"][server.number] },
    }),
  },
}))
vi.mock("@/features/catalog/store/marketplaceApi", () => ({
  marketplaceAPI: {
    listPackages: async () => ({
      packages: [{ name: "kt-first" }, { name: "kt-second" }]
        .slice(0, server.number)
        .map((p) => ({ ...p, description: "", versions: [] })),
      sources: [],
    }),
  },
}))

import CatalogTab from "@/features/catalog/CatalogTab.vue"
import DriveSettingsPanel from "@/features/drives/settings/DriveSettingsPanel.vue"
import NodeSettingsPanel from "@/features/settings/NodeSettingsPanel.vue"
import SoftwareSection from "@/features/settings/software/SoftwareSection.vue"

const Shown = { props: ["modelValue"], template: "<b>{{ modelValue }}</b>" }
const channel = (page) =>
  page.get("[data-test=update-channel] [aria-pressed=true]").attributes("data-option")
const values = (page) => page.findAll("b").map((one) => one.text())

it.each([
  ["process", NodeSettingsPanel, (page) => values(page)[0], "same", "separate"],
  ["drives", DriveSettingsPanel, (page) => values(page)[3], "1", "2"],
  ["updates", SoftwareSection, channel, "stable", "beta"],
  ["library", CatalogTab, (page) => String(page.text().includes("kt-second")), "false", "true"],
])(
  "the page of the %s shows what was changed while it is open",
  async (_, Page, read, old, now) => {
    server.number = 1
    setActivePinia(createPinia())
    const stubs = { ElInputNumber: Shown, ElRadioGroup: Shown, ElSelect: Shown }
    const page = mount(Page, { global: { stubs } })
    await flushPromises()
    expect(read(page)).toBe(old)

    server.number = 2
    for (const { kind, watcher } of [...watched]) if (kind === "settings") watcher.changed()
    await flushPromises()
    expect(read(page)).toBe(now)
    page.unmount()
  },
)
