/**
 * Size of the chats opened in the nodes of a graph, as a share of the size in
 * the Chat tab: one for all nodes, kept on this device. Until one is chosen it
 * is larger where a finger points than where a mouse does.
 */

import { computed, ref } from "vue"

import { readLocalPref, writeLocalPref } from "@/platform/prefs/uiPrefs"

const KEY = "kt.graph.chat.size"
const WITH_MOUSE = 0.8
const WITH_FINGER = 0.9
export const GRAPH_CHAT = Object.freeze({ min: 0.5, max: 1.5, step: 0.1 })

function within(value) {
  const size = Math.max(GRAPH_CHAT.min, Math.min(GRAPH_CHAT.max, value))
  return Math.round(size * 100) / 100
}
const initial = () =>
  globalThis.matchMedia?.("(pointer: coarse)").matches ? WITH_FINGER : WITH_MOUSE

const chosen = ref(null)

export function useGraphChatSize() {
  chosen.value ??= within(Number(readLocalPref(KEY)) || initial())
  const size = computed(() => chosen.value)

  function setSize(value) {
    chosen.value = within(Number(value) || initial())
    writeLocalPref(KEY, String(chosen.value))
  }

  /** One step smaller (-1) or larger (1). */
  const stepSize = (by) => setSize(size.value + by * GRAPH_CHAT.step)
  const canStep = (by) => within(size.value + by * GRAPH_CHAT.step) !== size.value
  const resetSize = () => setSize(initial())

  return { size, setSize, stepSize, canStep, resetSize }
}
