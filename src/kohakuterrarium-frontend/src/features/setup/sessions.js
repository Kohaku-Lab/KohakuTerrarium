/** The sessions setup opens: the first one, and the practice session. */

import { follow, loadSetup } from "@/features/setup/state"
import { leaveFirstMessage } from "@/features/shell/newSession/firstMessage"
import { useInstancesStore } from "@/features/shell/store/instances"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { setupAPI } from "@/features/setup/setupApi"

/** Open a session with the creature of `choice` and a first message to send. */
export async function openFirstSession(choice = "") {
  const { creature, folder, message } = await setupAPI.start(choice)
  const id = await useTabsStore().createSession({
    kind: "creature",
    configPath: creature,
    pwd: folder,
    onNode: "_host",
  })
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

export const errorOf = (error) => {
  const detail = error?.response?.data?.detail
  return typeof detail === "string" ? detail : error?.message || String(error)
}
