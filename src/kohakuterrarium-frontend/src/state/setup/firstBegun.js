/** The first session of somebody new, once it runs. */

import { leaveFirstMessage } from "@/state/newSession/firstMessage"
import { follow, loadSetup } from "@/state/setup/state"

/** The first session `id` runs: its first message waits in it unsent, and its answer ends the first run. */
export async function firstBegun(id, { message }) {
  leaveFirstMessage(id, { text: message, send: false })
  follow(id, "first")
  await loadSetup()
}
