/**
 * The two conversations of the creature or team that is open in Studio: its trial and its
 * talk with the keeper. While the page is visible it looks every two seconds, which
 * also has an idle trial take over files that changed.
 */

import { onMounted, onUnmounted, shallowRef, watch } from "vue"

import { leaveFirstMessage } from "@/state/newSession/firstMessage"
import { raiseAPI } from "@/features/studio/store/api"

import { isTeam, keyOf } from "./address"

const LOOK_MS = 2000

/**
 * `name()` is what `raiseAPI` calls it. `onMoved(name)` runs when it was given another name,
 * `onFiles()` when its files are others than the last time, `onFirst(state)` once, and
 * `onBecame(address, first)` when it grew into a team or a team is one creature again;
 * `first` says that it was so when the page opened.
 */
export function useRaising(name, { onMoved, onFiles, onFirst, onBecame = () => {} }) {
  const state = shallowRef(null)
  let timer = 0
  let looking = null
  let lookedAt = ""
  // Whose state it is that is known.
  let known = ""
  const isOpen = (at) => keyOf(at) === keyOf(name())
  // Counts what was asked for here, so that a look from before it is not taken for the state after.
  let asks = 0

  function take(found, asked) {
    if (!isOpen(asked)) return
    if (found.became) return void onBecame(found.became, false)
    if (found.team && !isTeam(asked))
      return void onBecame({ of: "teams", name: found.team }, known !== keyOf(asked))
    if (found.moved_to) {
      onMoved(found.moved_to)
      return
    }
    const before = state.value
    known = keyOf(asked)
    state.value = found
    if (!before) onFirst(found)
    else if (before.files !== found.files) onFiles()
  }

  /** Look now; the page goes on without an answer when the server is away. */
  async function look() {
    const asked = name()
    const at = asks
    if (!looking || lookedAt !== keyOf(asked)) {
      lookedAt = keyOf(asked)
      const mine = raiseAPI.look(asked).finally(() => looking === mine && (looking = null))
      looking = mine
    }
    try {
      const found = await looking
      if (at === asks) take(found, asked)
    } catch {
      // The next look tells.
    }
  }

  /** Do `work(name)`, which answers with the state after it. */
  async function change(work) {
    const asked = name()
    asks += 1
    try {
      take(await work(asked), asked)
    } finally {
      asks += 1
    }
  }

  /** Load the conversation, and send `text` in it when there is one. */
  const open = (kind, text = "") =>
    change(async (asked) => {
      const found = await raiseAPI.open(asked, kind)
      if (text) leaveFirstMessage(found[kind].session_id, { text })
      return found
    })
  const startOver = (kind) => change((asked) => raiseAPI.startOver(asked, kind))
  const workIn = (folder) => change((asked) => raiseAPI.workIn(asked, folder))
  const wake = (trigger, creature) => change((asked) => raiseAPI.wake(asked, trigger, creature))
  const give = (values) => change((asked) => raiseAPI.give(asked, values))

  watch(
    () => keyOf(name()),
    () => void look(),
  )
  const whenVisible = () => document.visibilityState === "visible" && void look()
  onMounted(() => {
    void look()
    timer = setInterval(whenVisible, LOOK_MS)
  })
  onUnmounted(() => clearInterval(timer))

  return { state, look, change, open, startOver, workIn, wake, give }
}
