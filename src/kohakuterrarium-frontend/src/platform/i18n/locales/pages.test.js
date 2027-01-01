/** The Library, the drive pages and the parts of a conversation speak every language the app ships. */

import { mount } from "@vue/test-utils"
import ElementPlus from "element-plus"
import { createPinia, setActivePinia } from "pinia"
import { beforeAll, describe, expect, it, vi } from "vitest"

import drives from "./sessions/drives"
import library from "./shell/library"

vi.mock("@/platform/api/api", () => ({
  packagesAPI: { list: vi.fn(async () => []), look: vi.fn(async () => false) },
  registryAPI: {},
  extensionsAPI: { list: vi.fn(async () => []) },
  configAPI: {
    getModels: vi.fn(async () => []),
    listCreatures: vi.fn(async () => []),
    listTerrariums: vi.fn(async () => []),
  },
  sessionAPI: {},
  settingsAPI: { getProfiles: vi.fn(async () => null), getBackends: vi.fn(async () => null) },
  statsAPI: {},
  terrariumAPI: {},
}))
vi.mock("@/features/catalog/store/marketplaceApi", () => ({
  marketplaceAPI: { listPackages: vi.fn(async () => ({ packages: [] })) },
}))

import ToolCallBlock from "@/features/chat/tools/ToolCallBlock.vue"
import FilePreviewBody from "@/features/chat/tools/bodies/FilePreviewBody.vue"
import AskTextRenderer from "@/features/chat/widgets/legacy/AskTextRenderer.vue"
import ConfirmRenderer from "@/features/chat/widgets/legacy/ConfirmRenderer.vue"
import NotificationRenderer from "@/features/chat/widgets/legacy/NotificationRenderer.vue"
import ProgressRenderer from "@/features/chat/widgets/legacy/ProgressRenderer.vue"
import SelectionRenderer from "@/features/chat/widgets/legacy/SelectionRenderer.vue"
import WidgetBlock from "@/features/chat/widgets/WidgetBlock.vue"
import WidgetSurfaceList from "@/features/chat/widgets/WidgetSurfaceList.vue"
import InlineUiBlock from "@/features/chat/widgets/ktui/InlineUiBlock.vue"
import ConversationMessage from "@/features/chat/message/row/ConversationMessage.js"
import DriveCountBadges from "@/features/drives/DriveCountBadges.vue"
import DriveDetail from "@/features/drives/DriveDetail.vue"
import DriveEditor from "@/features/drives/DriveEditor.vue"
import DriveSummaryRow from "@/features/drives/DriveSummaryRow.vue"
import CatalogCard from "@/features/catalog/CatalogCard.vue"
import CatalogTab from "@/features/catalog/CatalogTab.vue"
import InstallConfirmModal from "@/features/catalog/InstallConfirmModal.vue"
import InstallFromSourceModal from "@/features/catalog/InstallFromSourceModal.vue"
import InstalledPackagesAccordion from "@/features/catalog/InstalledPackagesAccordion.vue"
import SourceListSettings from "@/features/catalog/SourceListSettings.vue"
import AdminTokenModal from "@/features/accounts/auth/AdminTokenModal.vue"
import LoginPane from "@/features/accounts/auth/LoginPane.vue"
import AddHost from "@/features/accounts/hosts/add/AddHost.vue"
import HostRow from "@/features/accounts/hosts/list/HostRow.vue"
import NewTabMenu from "@/features/shell/tabs/strip/NewTabMenu.vue"
import TabItem from "@/features/shell/tabs/strip/TabItem.vue"
import ConfirmStopDialog from "@/features/session/tab/ConfirmStopDialog.vue"
import CodeEditorTab from "@/features/shell/tabs/kinds/CodeEditorTab.vue"
import InspectorHeader from "@/features/shell/tabs/kinds/inspector/InspectorHeader.vue"
import PlaceholderTab from "@/features/shell/tabs/kinds/PlaceholderTab.vue"
import StatsTab from "@/features/shell/tabs/kinds/StatsTab.vue"
import { SUPPORTED_LOCALES, useLocaleStore } from "@/platform/i18n/locale"
import { loadLocale } from "@/platform/i18n/locales"

beforeAll(() => loadLocale("ko"))

const SOURCES = import.meta.glob(
  [
    "/src/features/drives/*.vue",
    "/src/features/catalog/*.vue",
    "/src/features/history/viewer/tabs/DrivesTab.vue",
    "/src/features/drives/store/useDriveActions.js",
  ],
  { query: "?raw", import: "default", eager: true },
)
const named = new Proxy({}, { get: (_, name) => `{${name}}` })
const placeholders = (text) =>
  ((typeof text === "function" ? text(named) : text).match(/\{\w+\}/g) || []).sort()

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
const host = { send() {}, setState() {} }
const widget = (spec, more = {}) => ({ widget: { id: "w", renderer: "@@", spec, ...more }, host })
const run = { kind: "subagent", name: "@@", model: "@@", tools_used: ["@@"], children: [] }
const tokens = { turns: 2, total_tokens: 1200, prompt_tokens: 1000, completion_tokens: 200 }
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
  [ToolCallBlock, { tc: { ...run, ...tokens, status: "interrupted" }, expanded: true }],
  [ToolCallBlock, { tc: { ...run, ...tokens, status: "running" }, expanded: true }],
  [
    ToolCallBlock,
    {
      tc: { kind: "tool", name: "@@", resultMeta: { truncated: true, omitted_text_bytes: 9 } },
      expanded: true,
    },
  ],
  [FilePreviewBody, { call: { resultMeta: { canvas_preview: { file_path: "@@" } } } }],
  [AskTextRenderer, widget({})],
  [ConfirmRenderer, widget({ options: [] })],
  [NotificationRenderer, widget({ level: "warning" })],
  [ProgressRenderer, widget({ indeterminate: true })],
  [SelectionRenderer, widget({ multi: true, options: [] })],
  [SelectionRenderer, widget({ options: [] })],
  [WidgetBlock, widget({}, { closed: true })],
  [WidgetSurfaceList, { store: { messagesByTab: {} } }],
  [InlineUiBlock, { source: "", closed: false, streaming: true }],
  [ConversationMessage, { message: { role: "clear", messagesCleared: 3 } }],
  ...[
    { kind: "went_on", session: "a", file: "/a" },
    { kind: "away", machine: "@@", since: 1, until: 9000, messages: 2, turn: 1, here: 1, there: 2 },
    { kind: "damaged" },
    { kind: "damaged", from_old: true },
    { kind: "unreadable", entries: 2, others: 1, conversation: true },
  ].map((note) => [
    ConversationMessage,
    { message: { role: "file_note", note }, selectBranch: () => {} },
  ]),
  [ConversationMessage, { message: { role: "compact", round: 2, messagesCompacted: 4 } }],
  [ConversationMessage, { message: { role: "compact", status: "running" } }],
  [ConversationMessage, { message: { role: "compact", status: "skipped" } }],
  [AdminTokenModal, {}],
  [LoginPane, { cancellable: true }],
  [AddHost, {}],
  ...["ok", "token", "login", "unreachable", "mixed"].map((status) => [
    HostRow,
    { host: { id: null, url: "" }, answer: { status }, active: true },
  ]),
  [NewTabMenu, {}],
  [ConfirmStopDialog, { instance: { id: "1", config_name: "@@", type: "@@" } }],
  [StatsTab, { tab: {} }],
  [CodeEditorTab, { tab: { id: "1" } }],
  [PlaceholderTab, { tab: { id: "1" } }],
  [InspectorHeader, { target: "@@", instance: { status: "running", type: "@@" } }],
  ...["dashboard", "saved-sessions", "pearls", "catalog", "settings", "graph", "stats"].map(
    (kind) => [TabItem, { tab: { id: kind, kind } }],
  ),
  [ConversationMessage, { message: { role: "error", errorType: "Stopped", stopped: true } }],
]
// What stays as it is in every language: addresses, file names, fixed values.
const ADDRESSES = /(?:https?|ktconnect):\S+|registry\.yaml|\/path\/to\/pack|@[\w/.-]+|v1\b|\.link/g
const NAMES = new Set(
  "git URL URI JSON UI Studio Drives LLM MCP API QR KT KohakuTerrarium ktconnect zip sub root manual continue_when_ready self_propose user_confirm verifier goal d1"
    .replaceAll("_", " ")
    .split(" "),
)
const ElDialog = {
  props: ["title"],
  template: `<div>{{ title }}<slot /><slot name="footer" /></div>`,
}

it.each(PAGES.map(([page, props]) => [page.__name || page.name, page, props]))(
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
