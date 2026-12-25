import { beforeEach, describe, expect, it, vi } from "vitest"
import { createPinia, setActivePinia } from "pinia"

import { useDriveSettingsStore } from "./driveSettings"

vi.mock("@/features/drives/store/driveSettingsApi", () => {
  const fakeAPI = {
    status: vi.fn(),
    getConfig: vi.fn(),
    save: vi.fn(),
    apply: vi.fn(),
  }
  return { driveSettingsAPI: fakeAPI, default: fakeAPI }
})

import { driveSettingsAPI } from "@/features/drives/store/driveSettingsApi"

function _runtime(overrides = {}) {
  return {
    enabled: false,
    max_active_per_creature: 8,
    max_pending_per_graph: 100,
    max_consecutive_drive_turns: 3,
    dispatcher_concurrency: 4,
    spec_max_bytes: 16384,
    presentation_max_bytes: 8192,
    metadata_max_bytes: 4096,
    evidence_max_bytes: 16384,
    retry: { max_attempts: 5, initial_backoff_s: 2, max_backoff_s: 300, jitter: 0.1 },
    ...overrides,
  }
}

function _settings(registrations = {}, runtimeOverrides = {}) {
  return { schema_version: 1, runtime: _runtime(runtimeOverrides), registrations }
}

function _reg(name, extra = {}) {
  return {
    name,
    kind: name,
    schema_version: 1,
    min_schema_version: 1,
    source: "builtin",
    package: null,
    description: `${name} description`,
    verifier_mode: "none",
    has_prompt: false,
    conflict: false,
    conflict_reason: null,
    enabled: false,
    loaded: null,
    error: null,
    ...extra,
  }
}

/** Resolve status/getConfig with sensible defaults. */
function mockLoad({
  registrations = [_reg("generic")],
  settings = _settings(),
  revision = "rev1",
  parseError = null,
} = {}) {
  driveSettingsAPI.status.mockResolvedValue({
    node: "_host",
    settings_revision: revision,
    parse_error: parseError,
    runtime: settings.runtime,
    registrations,
  })
  driveSettingsAPI.getConfig.mockResolvedValue({ settings, revision })
}

beforeEach(() => {
  setActivePinia(createPinia())
  Object.values(driveSettingsAPI).forEach((fn) => fn.mockReset())
})

describe("driveSettings store", () => {
  it("load with parse_error keeps a usable default draft", async () => {
    driveSettingsAPI.status.mockResolvedValue({
      node: "_host",
      settings_revision: "bad",
      parse_error: "runtime.enabled must be a boolean",
      runtime: null,
      registrations: [],
    })
    driveSettingsAPI.getConfig.mockRejectedValue({
      response: { status: 400, data: { detail: "malformed" } },
    })
    const store = useDriveSettingsStore()
    await store.load()
    expect(store.parseError).toContain("boolean")
    expect(store.draft).not.toBeNull()
    expect(store.draft.runtime.enabled).toBe(false)
    expect(store.dirty).toBe(false)
  })

  it("toggleRegistration creates a draft entry and registrationView reflects it", async () => {
    mockLoad({ registrations: [_reg("generic")] })
    const store = useDriveSettingsStore()
    await store.load()
    expect(store.registrationView[0].enabled).toBe(false)
    expect(store.registrationView[0].displayState).toBe("available")
    store.toggleRegistration("generic", true)
    expect(store.draft.registrations.generic.enabled).toBe(true)
    expect(store.registrationView[0].enabled).toBe(true)
    expect(store.registrationView[0].displayState).toBe("enabled")
    expect(store.enabledCount).toBe(1)
    expect(store.dirty).toBe(true)
  })

  it("registrationView marks conflict and load-error states", async () => {
    mockLoad({
      registrations: [
        _reg("dup", { conflict: true, conflict_reason: "two claim kind" }),
        _reg("broken"),
      ],
      settings: _settings({ broken: { enabled: true, options: {} } }),
    })
    // broken enabled but failed to load
    driveSettingsAPI.status.mockResolvedValue({
      node: "_host",
      settings_revision: "r",
      parse_error: null,
      runtime: _runtime(),
      registrations: [
        _reg("dup", { conflict: true, conflict_reason: "two claim kind" }),
        _reg("broken", { enabled: true, loaded: false, error: "ImportError" }),
      ],
    })
    const store = useDriveSettingsStore()
    await store.load()
    const byName = Object.fromEntries(store.registrationView.map((r) => [r.name, r]))
    expect(byName.dup.displayState).toBe("conflict")
    expect(byName.broken.displayState).toBe("load-error")
  })

  /** The server as it is: it keeps what is saved and refuses a revision that is not its own. */
  function machine() {
    const kept = { settings: _settings(), revision: "v1", applied: [] }
    const known = () => ({ settings_revision: kept.revision, registrations: [_reg("generic")] })
    driveSettingsAPI.status.mockImplementation(async () => known())
    driveSettingsAPI.getConfig.mockImplementation(async () => structuredClone(kept))
    driveSettingsAPI.save.mockImplementation(async (settings, { expectedRevision }) => {
      if (expectedRevision !== kept.revision) throw { response: { status: 409, data: {} } }
      if (settings.runtime.dispatcher_concurrency > 99)
        throw { response: { status: 400, data: { detail: "too many" } } }
      kept.settings = JSON.parse(JSON.stringify(settings))
      kept.revision += "+"
      return { revision: kept.revision }
    })
    driveSettingsAPI.apply.mockImplementation(async () => {
      kept.applied.push(kept.revision)
      return { result: "applied_live", warnings: [] }
    })
    return kept
  }

  it("commit saves a change and has what runs take it", async () => {
    const kept = machine()
    const store = useDriveSettingsStore()
    await store.load()
    expect(await store.commit()).toBe("")
    store.setRuntimeEnabled(true)
    expect(await store.commit()).toBe("done")
    expect(kept.settings.runtime.enabled).toBe(true)
    expect(kept.applied).toEqual([kept.revision])
    expect([store.dirty, store.applied.result]).toEqual([false, "applied_live"])
    driveSettingsAPI.apply.mockRejectedValue({ response: { data: { detail: "forbidden" } } })
    store.setRuntimeEnabled(false)
    await store.commit()
    expect(store.applied).toEqual({ result: "rejected", warnings: ["forbidden"] })
  })

  it("commit never writes over what somebody else saved, and shows theirs", async () => {
    const kept = machine()
    const store = useDriveSettingsStore()
    await store.load()
    kept.settings = _settings({}, { dispatcher_concurrency: 9 })
    kept.revision = "theirs"
    store.setRuntimeEnabled(true)
    expect(await store.commit()).toBe("changed")
    expect(kept.settings.runtime).toMatchObject({ enabled: false, dispatcher_concurrency: 9 })
    expect(store.draft).toEqual(kept.settings)
    expect(kept.applied).toEqual([])
    store.setRuntimeEnabled(true)
    expect(await store.commit()).toBe("done")
    expect(kept.settings.runtime).toMatchObject({ enabled: true, dispatcher_concurrency: 9 })
  })

  it("commit goes back to the stored values when they are refused, and says why", async () => {
    const kept = machine()
    const store = useDriveSettingsStore()
    await store.load()
    store.draft.runtime.dispatcher_concurrency = 100
    expect(await store.commit()).toBe("refused")
    expect([store.refused, store.dirty]).toEqual(["too many", false])
    expect(store.draft).toEqual(kept.settings)
  })

  it("commit takes along a change that is made while it saves", async () => {
    const kept = machine()
    const store = useDriveSettingsStore()
    await store.load()
    store.setRuntimeEnabled(true)
    const first = store.commit()
    store.draft.runtime.dispatcher_concurrency = 6
    expect(await store.commit()).toBe("")
    expect(await first).toBe("done")
    expect(kept.settings.runtime.dispatcher_concurrency).toBe(6)
    expect(kept.applied).toEqual([kept.revision])
  })

  it("Drives and their kinds never contradict each other", async () => {
    machine()
    const store = useDriveSettingsStore()
    await store.load()
    store.setRuntimeEnabled(true)
    expect(store.draft.registrations.generic.enabled).toBe(true)
    store.toggleRegistration("generic", false)
    expect(store.runtimeEnabled).toBe(false)
  })

  // ── R1-37: a transient read failure must not expose saveable defaults ──
  it("a transient config-read failure leaves the draft unavailable", async () => {
    // status OK (no parse_error), config 500 (transient), runtime OK.
    driveSettingsAPI.status.mockResolvedValue({
      node: "_host",
      settings_revision: "r",
      parse_error: null,
      runtime: _runtime(),
      registrations: [_reg("generic")],
    })
    driveSettingsAPI.getConfig.mockRejectedValue({
      response: { status: 500, data: { detail: "boom" } },
    })
    const store = useDriveSettingsStore()
    await store.load()
    // No repair-defaults over a valid-but-unreachable remote config.
    expect(store.draft).toBeNull()
    expect(store.loaded).toBeNull()
    expect(store.error).toBeTruthy()
    expect(store.parseError).toBeNull()
  })

  it("a malformed config (400) still yields repair-defaults", async () => {
    driveSettingsAPI.status.mockResolvedValue({
      node: "_host",
      settings_revision: "bad",
      parse_error: null,
      runtime: null,
      registrations: [],
    })
    driveSettingsAPI.getConfig.mockRejectedValue({
      response: { status: 400, data: { detail: "malformed yaml" } },
    })
    const store = useDriveSettingsStore()
    await store.load()
    expect(store.draft).not.toBeNull()
    expect(store.draft.runtime.enabled).toBe(false)
    // The 400 detail surfaces as the parse error so the operator knows why.
    expect(store.parseError).toContain("malformed")
  })

  it("shows the machine chosen last when an earlier one answers after it", async () => {
    mockLoad()
    const store = useDriveSettingsStore()
    let late
    const slow = new Promise((done) => (late = done))
    driveSettingsAPI.getConfig.mockImplementation((node) =>
      node === "slow" ? slow : Promise.resolve({ settings: _settings(), revision: node }),
    )
    const first = store.setNode("slow")
    await store.setNode("quick")
    late({ settings: _settings({}, { enabled: true }), revision: "slow" })
    await first
    expect([store.savedRevision, store.runtimeEnabled]).toEqual(["quick", false])
  })

  it("setNode reloads for a different node", async () => {
    mockLoad()
    const store = useDriveSettingsStore()
    await store.load()
    expect(driveSettingsAPI.status).toHaveBeenCalledTimes(1)
    await store.setNode("worker-1")
    expect(store.node).toBe("worker-1")
    expect(driveSettingsAPI.status).toHaveBeenCalledTimes(2)
    // same node with a draft present is a no-op
    await store.setNode("worker-1")
    expect(driveSettingsAPI.status).toHaveBeenCalledTimes(2)
  })
})
