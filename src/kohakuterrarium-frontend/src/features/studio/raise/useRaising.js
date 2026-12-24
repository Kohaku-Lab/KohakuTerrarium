/**
 * The two conversations of the creature that is open in Studio: its trial and its
 * talk with the keeper. While the page is visible it looks every two seconds, which
 * also has an idle trial take over files that changed.
 */

import { onMounted, onUnmounted, shallowRef } from "vue"

import { leaveFirstMessage } from "@/features/shell/newSession/firstMessage"
import { raiseAPI } from "@/features/studio/api/api"

const LOOK_MS = 2000

/**
 * `name()` is the creature. `onMoved(name)` runs when it was given another name,
 * `onFiles()` when its files are others than the last time, `onFirst(state)` once.
 */
export function useRaising(name, { onMoved, onFiles, onFirst }) {
  const state = shallowRef(null)
  let timer = 0
  let looking = null

  function take(found, asked) {
    if (asked !== name()) return
    if (found.moved_to) {
      onMoved(found.moved_to)
      return
    }
    const before = state.value
    state.value = found
    if (!before) onFirst(found)
    else if (before.files !== found.files) onFiles()
  }

  /** Look now; the page goes on without an answer when the server is away. */
  async function look() {
    const asked = name()
    looking ||= raiseAPI.look(asked).finally(() => (looking = null))
    try {
      take(await looking, asked)
    } catch {
      // The next look tells.
    }
  }

  /** Load the conversation, and send `text` in it when there is one. */
  async function open(kind, text = "") {
    const asked = name()
    const found = await raiseAPI.open(asked, kind)
    if (text) leaveFirstMessage(found[kind].session_id, { text })
    take(found, asked)
  }

  async function startOver(kind) {
    const asked = name()
    take(await raiseAPI.startOver(asked, kind), asked)
  }

  async function workIn(folder) {
    const asked = name()
    take(await raiseAPI.workIn(asked, folder), asked)
  }

  const whenVisible = () => document.visibilityState === "visible" && void look()
  onMounted(() => {
    void look()
    timer = setInterval(whenVisible, LOOK_MS)
  })
  onUnmounted(() => clearInterval(timer))

  return { state, look, open, startOver, workIn }
}
