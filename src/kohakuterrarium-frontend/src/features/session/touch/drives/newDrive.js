/** What a phone sends to create a drive, and which kinds a machine runs. */

import { driveSettingsAPI } from "@/features/drives/store/driveSettingsApi"

const GOAL = "goal"
const TITLE_LENGTH = 120

/** The kinds `node` can create now, goals first; when it does not tell, a goal, which the server may still refuse. */
export async function creatableKinds(node) {
  try {
    const status = await driveSettingsAPI.runtimeStatus(node || "_host")
    if (status?.enabled === false) return []
    const kinds = [...new Set((status?.registrations || []).map((r) => r.kind).filter(Boolean))]
    return kinds.sort((a, b) => Number(b === GOAL) - Number(a === GOAL))
  } catch {
    return [GOAL]
  }
}

const lines = (text) =>
  text
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean)

/** The JSON object in `text`, `{}` for an empty one, or null. */
export function readSpec(text) {
  try {
    const value = JSON.parse(text.trim() || "{}")
    return value && typeof value === "object" && !Array.isArray(value) ? value : null
  } catch {
    return null
  }
}

/** The create request for a filled form, or null while something is missing. */
export function driveRequest(form) {
  const what = form.what.trim()
  if (!form.kind || !what) return null
  const goal = form.kind === GOAL
  if (goal && !form.creatureId) return null
  const spec = goal ? goalSpec(form, what) : readSpec(form.spec)
  if (!spec) return null
  return {
    kind: form.kind,
    title: what.replace(/\s+/g, " ").slice(0, TITLE_LENGTH),
    scope_type: "graph",
    spec,
    ...(form.creatureId ? { assignee_creature_id: form.creatureId } : {}),
  }
}

function goalSpec(form, objective) {
  const turns = Number(form.maxTurns)
  return {
    objective,
    success_criteria: lines(form.criteria),
    constraints: lines(form.constraints),
    autonomy: form.goesOn ? "continue_when_ready" : "manual",
    completion_policy: form.confirm ? "user_confirm" : "self_propose",
    budgets: Number.isInteger(turns) && turns > 0 ? { max_turns: turns } : {},
  }
}
