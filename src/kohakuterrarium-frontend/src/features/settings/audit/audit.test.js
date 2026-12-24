import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/features/settings/audit/auditApi", () => ({ auditAPI: { read: vi.fn() } }))

import { useAuditStore } from "@/features/settings/audit/audit"
import { useAuthStore } from "@/platform/hosts/auth"
import { auditAPI } from "@/features/settings/audit/auditApi"

const lasting = (id, node = "") => ({ id, node, level: "others", items: [], values: {}, fix: "" })
const running = (id) => ({ ...lasting(id), items: [{ label: "a", creature: "c1" }] })
const answer = (...findings) => auditAPI.read.mockResolvedValue({ findings, silent: [] })

async function looked(...findings) {
  answer(...findings)
  const audit = useAuditStore()
  await audit.load()
  audit.markSeen()
  return audit
}

beforeEach(() => {
  localStorage.clear()
  setActivePinia(createPinia())
  auditAPI.read.mockReset()
})

describe("what counts as newly opened", () => {
  it("is nothing on a device that never looked", async () => {
    answer(lasting("reach.no_login"))
    const audit = useAuditStore()
    await audit.load()
    expect(audit.fresh).toEqual([])
  })

  it("is what was not there at the last look, until the page is seen", async () => {
    const audit = await looked(lasting("a"))
    answer(lasting("a"), lasting("b"))
    await audit.load()
    expect(audit.fresh).toEqual(["b@"])
    audit.markSeen()
    await audit.load()
    expect(audit.fresh).toEqual([])
  })

  it("leaves out what the user has just chosen knowingly, and nothing else", async () => {
    useAuthStore().capabilitiesByHost = { _same_origin: {} }
    const audit = await looked()
    answer(lasting("approvals.off"), lasting("approvals.off", "gpu"), lasting("b"))
    await audit.accept("approvals.off")
    expect(audit.fresh).toEqual(["approvals.off@gpu", "b@"])
    await audit.load()
    expect(audit.fresh).toEqual(["approvals.off@gpu", "b@"])
  })

  it("leaves out what only follows from the creatures that run", async () => {
    const audit = await looked()
    answer(running("creatures.free"))
    await audit.load()
    expect(audit.fresh).toEqual([])
  })

  it.each(["note", "chosen"])("leaves out what is only stated: %s", async (level) => {
    const audit = await looked()
    answer({ ...lasting("reach.stated"), level })
    await audit.load()
    expect(audit.fresh).toEqual([])
  })

  it("is something closed and opened again, but not a machine that was away", async () => {
    const audit = await looked(lasting("a"), lasting("a", "gpu"))
    answer()
    await audit.load()
    expect(audit.fresh).toEqual([])
    answer(lasting("a"), lasting("a", "gpu"))
    await audit.load()
    expect(audit.fresh).toEqual(["a@"])
  })
})

describe("the look in the background", () => {
  const host = (capabilities, user = null) => {
    const auth = useAuthStore()
    auth.capabilitiesByHost = { _same_origin: capabilities }
    auth.sameOriginUser = user
  }

  it("is left out when it would ask for a login", async () => {
    answer(lasting("a"))
    const audit = useAuditStore()
    host({ admin_token: { enabled: true } })
    await audit.loadQuietly()
    host({ multi_user: { enabled: true } }, { role: "user" })
    await audit.loadQuietly()
    expect(auditAPI.read).not.toHaveBeenCalled()
    host({ multi_user: { enabled: true }, admin_token: { enabled: true } }, { role: "admin" })
    await audit.loadQuietly()
    expect(audit.findings).toHaveLength(1)
  })

  it("waits until the page knows what the host asks for", async () => {
    answer(lasting("a"))
    const audit = useAuditStore()
    await audit.loadQuietly()
    expect(audit.host).toBe("")
    host({})
    await audit.loadQuietly()
    expect(audit.findings).toHaveLength(1)
  })

  it("says nothing when the host cannot answer", async () => {
    host({})
    auditAPI.read.mockRejectedValue(new Error("gone"))
    const audit = useAuditStore()
    await audit.loadQuietly()
    expect(audit.findings).toEqual([])
  })
})
