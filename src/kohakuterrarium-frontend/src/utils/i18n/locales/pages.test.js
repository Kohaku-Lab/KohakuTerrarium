/** The Library and the drive pages speak every language the app ships. */

import { mount } from "@vue/test-utils"
import ElementPlus from "element-plus"
import { createPinia, setActivePinia } from "pinia"
import { describe, expect, it, vi } from "vitest"

import drives from "./drives"
import library from "./library"

vi.mock("@/utils/api", () => ({
  packagesAPI: { list: vi.fn(async () => []) },
  registryAPI: {},
  extensionsAPI: { list: vi.fn(async () => []) },
}))
vi.mock("@/utils/marketplaceApi", () => ({
  marketplaceAPI: { listPackages: vi.fn(async () => ({ packages: [] })) },
}))

import DriveCountBadges from "@/components/drives/DriveCountBadges.vue"
import DriveDetail from "@/components/drives/DriveDetail.vue"
import DriveEditor from "@/components/drives/DriveEditor.vue"
import DriveSummaryRow from "@/components/drives/DriveSummaryRow.vue"
import CatalogCard from "@/components/panels/catalog/CatalogCard.vue"
import CatalogTab from "@/components/panels/catalog/CatalogTab.vue"
import InstallConfirmModal from "@/components/panels/catalog/InstallConfirmModal.vue"
import InstallFromSourceModal from "@/components/panels/catalog/InstallFromSourceModal.vue"
import InstalledPackagesAccordion from "@/components/panels/catalog/InstalledPackagesAccordion.vue"
import SourceListSettings from "@/components/panels/catalog/SourceListSettings.vue"
import { SUPPORTED_LOCALES, useLocaleStore } from "@/stores/locale"

const SOURCES = import.meta.glob(
  [
    "/src/components/drives/*.vue",
    "/src/components/panels/DrivesPanel.vue",
    "/src/components/panels/catalog/*.vue",
    "/src/components/sessions/tabs/DrivesTab.vue",
    "/src/composables/useDriveActions.js",
  ],
  { query: "?raw", import: "default", eager: true },
)
const placeholders = (text) => (text.match(/\{\w+\}/g) || []).sort()

describe.each(Object.entries({ drives, library }))("%s", (name, words) => {
  it.each(SUPPORTED_LOCALES)("has every text with its placeholders in %s", (locale) => {
    expect(Object.keys(words[locale])).toEqual(Object.keys(words.en))
    for (const [key, text] of Object.entries(words[locale]))
      expect([key, !!text, placeholders(text)]).toEqual([key, true, placeholders(words.en[key])])
  })

  it("has every key its pages ask for", () => {
    const prefix = name === "drives" ? "drive." : ""
    const asked = Object.entries(SOURCES)
      .filter(([path]) => path.includes("/catalog/") === (name === "library"))
      .flatMap(([, text]) => [...text.matchAll(/\bt\(\s*["']([\w.-]+)["']/g)].map((m) => m[1]))
      .filter((key) => name === "drives" || key.startsWith("library."))
    expect(asked.length).toBeGreaterThan(40)
    expect(asked.filter((key) => !(prefix + key in words.en))).toEqual([])
  })
})

const record = {
  drive_id: "d1",
  kind: "goal",
  title: "@@",
  status: "blocked",
  status_reason: "@@",
  revision: 2,
  owner: "user:@@",
  scope_type: "graph",
  scope_id: "@@",
  assignment_state: "orphaned",
  availability: "registration_disabled",
  durability: "persistent",
  created_at: "2020-01-01T00:00:00Z",
}
const allowedActions =
  "report_progress update transition propose_terminal verify_terminal assign unassign transfer_owner".split(
    " ",
  )
const pkg = { name: "@@", tags: ["official"], versions: [{ tag: "v1" }], tools: ["@@"], path: "@@" }
const deliveries = [{ delivery_id: "x", state: "dead_letter", attempt: 1, reason: "retry" }]
const flags = { deadLetter: true }
const PAGES = [
  [
    DriveDetail,
    { record, allowedActions, deliveries, flags, pendingProposal: "p", closable: true },
  ],
  [DriveSummaryRow, { record, flags }],
  [DriveCountBadges, { counts: { active: 1, blocked: 1, waiting: 1, paused: 1, deadLetter: 1 } }],
  [DriveEditor, { modelValue: true, kinds: ["goal"], conflict: { server: record } }],
  [CatalogTab, {}],
  [CatalogCard, { pkg }],
  [InstallConfirmModal, { open: true, pkg }],
  [InstallFromSourceModal, { open: true }],
  [SourceListSettings, { open: true }],
  [
    InstalledPackagesAccordion,
    { packages: [pkg], updatingSet: new Set(), marketplaceByName: () => null },
  ],
]
// What stays as it is in every language: addresses, file names, fixed values.
const ADDRESSES = /https?:\S+|registry\.yaml|\/path\/to\/pack|@[\w/.-]+|v1\b|\.link/g
const NAMES = new Set(
  "git URL JSON UI Drives LLM root manual continue_when_ready self_propose user_confirm verifier goal d1"
    .replaceAll("_", " ")
    .split(" "),
)
const ElDialog = {
  props: ["title"],
  template: `<div>{{ title }}<slot /><slot name="footer" /></div>`,
}

it.each(PAGES.map(([page, props]) => [page.__name, page, props]))(
  "%s shows no English in Korean",
  (_name, page, props) => {
    setActivePinia(createPinia())
    useLocaleStore().locale = "ko"
    const wrapper = mount(page, {
      props,
      global: { plugins: [ElementPlus], stubs: { ElDialog, teleport: true } },
    })
    const hints = wrapper
      .findAll("[title], [placeholder]")
      .flatMap((node) => [node.attributes("title"), node.attributes("placeholder")])
    const shown = [wrapper.text(), ...hints.filter(Boolean)].join(" ")
    expect(
      shown
        .replace(ADDRESSES, "")
        .match(/[A-Za-z]{2,}/g)
        ?.filter((w) => !NAMES.has(w)) || [],
    ).toEqual([])
    wrapper.unmount()
  },
)
