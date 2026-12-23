/** The sessions setup opens: the first one, and the practice session. */

import { follow, loadSetup } from "@/features/setup/state"
import { leaveFirstMessage } from "@/features/shell/newSession/firstMessage"
import { rememberConfig } from "@/features/shell/newSession/lastConfig"
import { rememberWorkdir } from "@/features/shell/newSession/lastWorkdir"
import { useInstancesStore } from "@/features/shell/store/instances"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { setupAPI } from "@/features/setup/setupApi"

/** Open a session with the creature of `choice` and a first message to send, in the practice folder unless `where` names one. */
export async function openFirstSession(choice = "", where = "") {
  const { creature, folder, message } = await setupAPI.start(choice)
  const pwd = where || folder
  const id = await useTabsStore().createSession({
    kind: "creature",
    configPath: creature,
    pwd,
    onNode: "_host",
  })
  rememberConfig("_host", { kind: "creature", configPath: creature })
  rememberWorkdir("_host", pwd)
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
