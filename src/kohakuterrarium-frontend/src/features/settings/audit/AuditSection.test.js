import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/state/audit/auditApi", () => ({
  auditAPI: { read: vi.fn(), ask: vi.fn(), forget: vi.fn(), inviteOnly: vi.fn() },
}))
vi.mock("@/state/remote/api", () => ({ remoteAccessAPI: { removeDevice: vi.fn() } }))
vi.mock("@/platform/links/openLinks", async (original) => ({
  ...(await original()),
  openExternal: vi.fn(),
}))

vi.mock("@/state/settings/settingsNav", async (original) => ({
  ...(await original()),
  openSettingsSection: vi.fn(),
}))

import { useAdminStore } from "@/features/accounts/store/admin"
import { useAuthStore } from "@/platform/hosts/auth"
import { openSettingsSection } from "@/state/settings/settingsNav"
import { useConversationsStore } from "@/state/sessions/conversations"
import { useTabsStore } from "@/state/tabs/tabs"
import { auditAPI } from "@/state/audit/auditApi"
import { openExternal } from "@/platform/links/openLinks"
import { remoteAccessAPI } from "@/state/remote/api"
import AuditSection from "./AuditSection.vue"

const finding = (id, more = {}) => ({
  id,
  node: "",
  level: "owner",
  values: {},
  items: [],
  fix: "",
  title: "host title",
  meaning: "host meaning",
  ...more,
})
const REACH = finding("reach.no_login", {
  level: "others",
  values: { address: "0.0.0.0" },
  fix: "login",
})

async function show(findings, silent = []) {
  auditAPI.read.mockResolvedValue({ findings, silent })
  const page = mount(AuditSection, { props: { title: "Check" } })
  await flushPromises()
  return page
}
const row = (page, id) => page.get(`[data-finding="${id}"]`)

beforeEach(() => {
  localStorage.clear()
  setActivePinia(createPinia())
  vi.clearAllMocks()
  Object.values(auditAPI).forEach((call) => call.mockResolvedValue({}))
})

describe("AuditSection", () => {
  it("shows what the others leave open at once, and reads on until a late machine said it", async () => {
    vi.useFakeTimers()
    try {
      auditAPI.read.mockResolvedValue({ findings: [REACH], silent: [], coming: ["pi"] })
      const page = mount(AuditSection, { props: { title: "Check" } })
      await flushPromises()
      expect(row(page, "reach.no_login").exists()).toBe(true)
      expect(page.get('[data-test="audit-coming"]').text()).toContain("pi")
      const late = finding("made.later", { node: "pi" })
      auditAPI.read.mockResolvedValue({ findings: [REACH, late], silent: [], coming: [] })
      await vi.advanceTimersByTimeAsync(2000)
      await flushPromises()
      expect(row(page, "made.later").text()).toContain("pi")
      expect(page.find('[data-test="audit-coming"]').exists()).toBe(false)
      const asked = auditAPI.read.mock.calls.length
      await vi.advanceTimersByTimeAsync(10000)
      expect(auditAPI.read).toHaveBeenCalledTimes(asked)
    } finally {
      vi.useRealTimers()
    }
  })

  it("says what each thing means, and uses the host's words for one it does not know", async () => {
    const page = await show([REACH, finding("made.later", { node: "gpu" })], ["pi"])
    expect(row(page, "reach.no_login").text()).toContain("0.0.0.0")
    expect(row(page, "reach.no_login").text()).not.toContain("host title")
    expect(row(page, "made.later").text()).toContain("host title")
    expect(row(page, "made.later").text()).toContain("gpu")
    expect(row(page, "made.later").find("button").exists()).toBe(false)
    expect(page.find('[data-test="audit-none-others"]').exists()).toBe(false)
    expect(page.get('[data-test="audit-silent"]').text()).toContain("pi")
    await row(page, "reach.no_login").get("button").trigger("click")
    expect(openSettingsSection).toHaveBeenCalledWith("account", { anchor: "people" })
  })

  it("names the machines without encryption and opens the guide for them", async () => {
    const page = await show([
      finding("lab.unencrypted", { level: "others", items: [{ label: "far" }], fix: "lab_guide" }),
    ])
    expect(row(page, "lab.unencrypted").text()).toContain("far")
    expect(row(page, "lab.unencrypted").text()).not.toContain("host title")
    await row(page, "lab.unencrypted").get("button").trigger("click")
    expect(openExternal.mock.calls[0][0]).toMatch(
      /docs\/en\/guides\/laboratory\.md#encryption-between-the-machines$/,
    )
  })

  it("states what the settings chose without a warning, and not that nothing is open", async () => {
    const chosen = ["reach.public_allowed", "reach.token_local"]
    const page = await show(chosen.map((id) => finding(id, { level: "chosen" })))
    for (const id of chosen) {
      expect(row(page, id).text()).toContain("website open in a browser")
      const mark = row(page, id).get('[role="img"]')
      expect(mark.attributes("aria-label")).toBe("Follows from your settings")
      expect(mark.classes().join(" ")).not.toMatch(/coral|amber/)
    }
    expect(page.find('[data-test="audit-none-others"]').exists()).toBe(false)
  })

  it("says when nothing is open to others, and only once it knows", async () => {
    auditAPI.read.mockRejectedValue(new Error("no route"))
    const page = mount(AuditSection, { props: { title: "Check" } })
    await flushPromises()
    expect(page.find('[data-test="audit-none-others"]').exists()).toBe(false)
    expect(page.get('[role="alert"]').text()).toContain("no route")
    auditAPI.read.mockResolvedValue({ findings: [], silent: [] })
    await page.get('[data-test="audit-reload"]').trigger("click")
    await flushPromises()
    expect(page.find('[data-test="audit-none-others"]').exists()).toBe(true)
    expect(page.find('[role="alert"]').exists()).toBe(false)
  })

  it("closes one thing and looks again", async () => {
    useConversationsStore().rows = [{ runtime_id: "g1", saved_name: "s1", title: "Tea shop" }]
    const page = await show([
      finding("approvals.off", { fix: "ask", node: "gpu" }),
      finding("accounts.open_registration", { fix: "invite_only", level: "others" }),
      finding("approvals.remembered", {
        fix: "forget",
        items: [
          { label: "bash", detail: "alice", tool: "bash", creature: "c1", session: "g1" },
          { label: "browser_*", detail: "a, b", tool: "browser_*", creature: "c2", session: "g2" },
        ],
      }),
    ])
    // The yes belongs to the session: its name, or all who are in it.
    expect(row(page, "approvals.remembered").text()).toContain("Tea shop")
    expect(row(page, "approvals.remembered").text()).toContain("a, b")
    const check = vi.spyOn(useAuthStore(), "check").mockResolvedValue({})
    const press = async (id) => {
      await row(page, id).get("[data-fix]").trigger("click")
      await flushPromises()
    }
    await press("approvals.off")
    expect(auditAPI.ask).toHaveBeenCalledWith("gpu")
    await press("accounts.open_registration")
    expect(auditAPI.inviteOnly).toHaveBeenCalled()
    expect(check).toHaveBeenCalled()
    expect(row(page, "approvals.remembered").text()).not.toContain("browser_*")
    await press("approvals.remembered")
    expect(auditAPI.forget).toHaveBeenCalledWith({ node: "", creature: "c1", tool: "bash" })
    expect(auditAPI.read).toHaveBeenCalledTimes(4)
  })

  it("keeps the reason when closing failed", async () => {
    const page = await show([finding("approvals.off", { fix: "ask" })])
    auditAPI.ask.mockRejectedValue(new Error("disk full"))
    await row(page, "approvals.off").get("[data-fix]").trigger("click")
    await flushPromises()
    expect(page.get('[role="alert"]').text()).toContain("disk full")
    expect(page.find('[data-finding="approvals.off"]').exists()).toBe(true)
  })

  it("opens the session of a creature and the list of packages", async () => {
    const items = [{ label: "alice", creature: "c1", session: "g1" }]
    const packages = Array.from({ length: 8 }, (_, i) => ({ label: `p${i}` }))
    const page = await show([
      finding("creatures.free", { fix: "session", items }),
      finding("packages.full_access", { fix: "library", items: packages }),
    ])
    const tabs = useTabsStore()
    await row(page, "creatures.free").get("[data-fix]").trigger("click")
    expect(tabs.activeId).toBe("attach:g1")
    const list = row(page, "packages.full_access")
    expect(list.findAll("li")).toHaveLength(6)
    await list.get('[data-test="audit-more"]').trigger("click")
    expect(list.findAll("li")).toHaveLength(8)
    await list.get("[data-fix]").trigger("click")
    expect(tabs.activeId).toBe("catalog")
  })

  it("names the tunnel's address and leads to the page that closes it", async () => {
    const values = { address: "https://a.example", devices: "2" }
    const page = await show([finding("reach.tunnel", { fix: "remote", values })])
    const tunnel = row(page, "reach.tunnel")
    expect(tunnel.text()).toContain("https://a.example only paired devices get in (2 so far)")
    await tunnel.get("[data-fix]").trigger("click")
    expect(openSettingsSection).toHaveBeenCalledWith("remote")
    expect(auditAPI.read).toHaveBeenCalledTimes(1)
  })

  it("removes one of two devices with the same name, and leads to the accounts", async () => {
    const items = ["d1", "d2"].map((device) => ({ label: "Phone", detail: "2026-08-01", device }))
    const values = { days: "90" }
    const page = await show([
      finding("devices.unused", { fix: "remove_device", items, values }),
      finding("accounts.full", { fix: "accounts", level: "others", values: { count: "1" } }),
    ])
    expect(row(page, "accounts.full").text()).toContain("1 account besides")
    const unused = row(page, "devices.unused")
    expect(unused.text()).toContain("not used for 90 days")
    await unused.findAll("[data-fix]")[1].trigger("click")
    await flushPromises()
    expect(remoteAccessAPI.removeDevice.mock.calls).toEqual([["d2"]])
    expect(auditAPI.read).toHaveBeenCalledTimes(2)
    await row(page, "accounts.full").get("[data-fix]").trigger("click")
    expect(useTabsStore().activeId).toBe("admin")
  })

  it("shows an administrator what each account may do, and nobody else", async () => {
    const reach = (page) => page.find('[data-test="account-reach"]').exists()
    expect(reach(await show([]))).toBe(false)
    const auth = useAuthStore()
    auth.capabilitiesByHost = { _same_origin: { multi_user: { enabled: true } } }
    auth.sameOriginUser = { id: 1, username: "root", role: "admin" }
    vi.spyOn(useAdminStore(), "fetchUsers").mockResolvedValue([])
    expect(reach(await show([]))).toBe(true)
  })
})
