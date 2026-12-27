/** The sessions setup opens: the first one, and the practice session. */

import { follow, loadSetup } from "@/state/setup/state"
import { leaveFirstMessage } from "@/state/newSession/firstMessage"
import { useAuditStore } from "@/state/audit/audit"
import { useInstancesStore } from "@/state/sessions/instances"
import { useTabsStore } from "@/state/tabs/tabs"
import { setupAPI } from "@/state/setup/setupApi"

/**
 * What the window for a new session is opened with to begin as `choice` says, `ready`, `own` or
 * "": the creature, and in `begin` the practice folder, a first message as a suggestion, and
 * the package that is being fetched for the creature.
 */
export async function beginWith(choice = "") {
  const { creature, folder, message, waits } = await setupAPI.start(choice)
  // What the user takes here is no news to them on the audit page.
  if (choice === "ready" && !waits) void useAuditStore().accept("packages.full_access")
  return { kind: "creature", configPath: creature, begin: { practice: folder, message, waits } }
}

/** The first session `id` runs: its first message waits in it unsent, and its answer ends the first run. */
export async function firstBegun(id, { message }) {
  leaveFirstMessage(id, { text: message, send: false })
  follow(id, "first")
  await loadSetup()
}

/** Start the tutorial, with the `demo` when no model is connected. */
export async function openTutorial({ demo = false } = {}) {
  const view = await setupAPI.tutorialStep("start", { demo })
  await showPractice(view.session_id)
  void loadSetup()
}

/** Show the practice session `id`, in place of the one it was before. */
export async function showPractice(id, before = "") {
  const tabs = useTabsStore()
  follow(id, "lesson")
  await useInstancesStore().fetchAll()
  if (before && before !== id) await tabs.closeSurface(before, "chat")
  await tabs.openSurface(id, "chat", { config_name: "guide" })
}

export { apiErrorDetail as errorOf } from "@/platform/api/apiErrors"
