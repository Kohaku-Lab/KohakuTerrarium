import { reactive, watch } from "vue"

import { isProposal } from "@/features/questions/model"
import { sessionAPI } from "@/platform/api/api"

/** The id of the question of `ask` that `item` stands for, "" for anything else. */
export function questionId(item) {
  const id = item.message ? item.key : item.asked?.id
  return /^q_/.test(id || "") ? id : ""
}

/** The name by which the server finds the session of `item`. */
export const sessionOf = (item) => item.row?.saved_name || item.sessionId

const isHandedIn = (item) =>
  item.message ? isProposal(item.message.payload) : !!item.asked?.for_user

/**
 * What became of the work that the proposals among `items` (a ref) hand in: by question id
 * `{in: branch}` once it is part of that branch, `{gone: name}` when something of it does not
 * exist any more. Asked of the server once for each session and what is open in it.
 */
export function useSinceAsked(items) {
  const since = reactive({})
  const asked = new Map()
  watch(
    items,
    (now) => {
      const open = new Map()
      for (const item of now) {
        const id = !item.symbiont && isHandedIn(item) && questionId(item)
        if (id) open.set(sessionOf(item), [...(open.get(sessionOf(item)) || []), id])
      }
      for (const [session, ids] of open) {
        const key = ids.sort().join()
        if (asked.get(session) === key) continue
        asked.set(session, key)
        sessionAPI.questionsSince(session).then(
          (found) => ids.forEach((id) => (since[id] = found[id])),
          () => asked.delete(session),
        )
      }
    },
    { immediate: true },
  )
  return since
}
