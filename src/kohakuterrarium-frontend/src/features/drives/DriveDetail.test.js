/**
 * DriveDetail mounted interaction tests (coverage-and-verification §Product
 * surfaces). Pins R1-38:
 *
 *  - the "Wake" control invokes the dedicated wake op (emits ``wake``), never a
 *    generic transition to ``waiting``;
 *  - the progress + audit timelines render from ``detail.progress`` /
 *    ``detail.audit`` (loaded separately from the record).
 */

import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it } from "vitest"
import ElementPlus from "element-plus"

import DriveDetail from "./DriveDetail.vue"

beforeEach(() => setActivePinia(createPinia()))

function _rec(extra = {}) {
  return {
    drive_id: "d1",
    kind: "generic",
    revision: 3,
    title: "Ship it",
    status: "waiting",
    status_reason: null,
    scope_type: "graph",
    scope_id: "g1",
    priority: 0,
    owner: "user:alice",
    owner_scope: "actor",
    created_by: "user:alice",
    created_at: "2026-07-01T00:00:00+00:00",
    updated_at: "2026-07-01T00:00:00+00:00",
    assignee_creature_id: null,
    assignment_state: "unassigned",
    availability: "available",
    durability: "persistent",
    spec: {},
    presentation: {},
    metadata: {},
    ...extra,
  }
}

describe("DriveDetail - a pause after turns with nothing done", () => {
  it("says when it goes on, only while it waits", async () => {
    const at = new Date(Date.now() + 5_000).toISOString()
    const wrapper = mountDetail({ record: _rec({ status: "active", goes_on_at: at }) })
    expect(wrapper.get("[data-test=drive-goes-on]").text()).toMatch(/1 min/)
    await wrapper.setProps({ record: _rec({ status: "active" }) })
    expect(wrapper.find("[data-test=drive-goes-on]").exists()).toBe(false)
  })
})

function mountDetail(props) {
  return mount(DriveDetail, {
    props: { record: _rec(), allowedActions: ["read", "transition"], ...props },
    global: { plugins: [ElementPlus] },
  })
}

function buttonByText(w, text) {
  return w.findAll("button").find((b) => b.text().trim() === text)
}

describe("DriveDetail — R1-38 wake wiring", () => {
  it("a WAITING drive's Wake button emits wake, not a transition", async () => {
    const w = mountDetail({ record: _rec({ status: "waiting" }) })
    const wake = buttonByText(w, "Wake")
    expect(wake).toBeTruthy()
    await wake.trigger("click")
    expect(w.emitted("wake")).toBeTruthy()
    // It must NOT fall back to the generic transition path.
    expect(w.emitted("transition")).toBeFalsy()
  })

  it("shows Resume (not Wake) for a paused drive", () => {
    const w = mountDetail({ record: _rec({ status: "paused" }) })
    expect(buttonByText(w, "Wake")).toBeFalsy()
    expect(buttonByText(w, "Resume")).toBeTruthy()
  })
})

describe("DriveDetail — terminal proposals need an active drive", () => {
  const proposer = ["read", "propose_terminal"]

  it("starts a cancelled drive again and offers no other move on it", async () => {
    const w = mountDetail({ record: _rec({ status: "cancelled" }) })
    await buttonByText(w, "Start again").trigger("click")
    expect(w.emitted("transition")).toEqual([["active"]])
    for (const move of ["Pause", "Mark blocked", "Cancel"])
      expect(buttonByText(w, move)).toBeUndefined()
  })

  it("offers no move on a drive that ended for good", () => {
    const w = mountDetail({ record: _rec({ status: "completed" }) })
    expect(w.find("[data-test='drive-resume']").exists()).toBe(false)
    expect(buttonByText(w, "Cancel")).toBeUndefined()
  })

  it.each(["waiting", "paused", "blocked"])("hides Propose complete on a %s drive", (status) => {
    const w = mountDetail({ record: _rec({ status }), allowedActions: proposer })
    expect(buttonByText(w, "Propose complete")).toBeFalsy()
  })
})

describe("DriveDetail — R1-38 timeline sections", () => {
  it("renders progress and audit from the detail payload", () => {
    const w = mountDetail({
      record: _rec({ status: "active" }),
      detail: {
        progress: [
          {
            progress_id: "p1",
            actor: "user:alice",
            summary: "did step one",
            created_at: "2026-07-02T00:00:00+00:00",
          },
        ],
        audit: [
          {
            audit_id: "a1",
            operation: "create",
            actor: "user:alice",
            created_at: "2026-07-01T00:00:00+00:00",
          },
        ],
      },
    })
    const text = w.text()
    expect(text).toContain("did step one")
    expect(text).toContain("Progress")
    expect(w.get("[data-test=drive-operation]").text()).toBe("created")
    expect(text).toContain("Recent changes")
  })
})

describe("DriveDetail - what KT wrote down of it", () => {
  it("is said in words, and what KT does not know stays readable", () => {
    const spec = {
      objective: "Ship the shop",
      success_criteria: ["tests pass", "docs done"],
      constraints: [],
      completion_policy: "user_confirm",
      autonomy: "continue_when_ready",
      budgets: { max_turns: 5, max_tool_calls: null, max_walltime_s: 90 },
      ticket_id: { board: "shop", urgent: true },
    }
    const w = mountDetail({
      record: _rec({ kind: "goal", status: "blocked", status_reason: "assignee_removed", spec }),
      detail: {
        audit: [
          {
            audit_id: "a1",
            operation: "readiness_error_block",
            actor: "service",
            created_at: "2026-07-01T00:00:00+00:00",
          },
        ],
      },
    })
    const fact = (key) => w.get(`[data-test=drive-fact-${key}]`).text()
    expect(fact("completion_policy")).toBe("you confirm it")
    expect(fact("max_walltime_s")).toBe("1.5")
    expect(fact("success_criteria")).toContain("docs done")
    expect(fact("urgent")).toBe("yes")
    const text = w.text()
    for (const said of ["Ship the shop", "ticket id", "the creature that had it was removed"])
      expect(text).toContain(said)
    expect(text).not.toMatch(/[a-z]_[a-z]|[{}]|null/)
  })
})

describe("DriveDetail — assignee", () => {
  it("names the creature and what became of the assignment", () => {
    const record = _rec({ assignee_creature_id: "coder", assignment_state: "orphaned" })
    expect(mountDetail({ record }).text()).toMatch(/coder\s*· orphaned/)
  })
})

describe("DriveDetail - what is stored", () => {
  it("shows the proof and the changes as they are stored after one press, and in words again", async () => {
    const proof = { summary: "All jars counted", checked: true }
    const audit = [
      {
        audit_id: "a1",
        operation: "operator_grant",
        actor: "user:alice",
        created_at: "2026-07-01T00:00:00+00:00",
        details: { grants: ["drive.admin"] },
      },
    ]
    const w = mountDetail({
      record: _rec({ status: "completed", terminal_evidence: proof }),
      detail: { audit },
    })
    expect(w.text()).not.toContain("operator_grant")
    const presses = w.findAll("[data-test=drive-raw]")
    for (const press of presses) await press.trigger("click")
    expect(w.findAll("pre").map((one) => JSON.parse(one.text()))).toEqual([proof, audit])
    for (const press of presses) await press.trigger("click")
    expect(w.find("pre").exists()).toBe(false)
    expect(w.text()).toContain("All jars counted")
  })
})
