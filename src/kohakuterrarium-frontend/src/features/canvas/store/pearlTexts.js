/**
 * What the user is writing in the pearls of one session, by the key of the pearl:
 * `{basedOn, kind, title, content}`, kept on this device until saved or dropped. With
 * `waits` it is saved without them, on the host and account in `place`. Every place of
 * this window that shows a pearl has the same texts.
 */

import { defineStore } from "pinia"
import { onScopeDispose, ref } from "vue"

import { keepText, readTexts, textsKey } from "@/features/canvas/waiting/waitingTexts"
import { getRuntimeScope } from "@/platform/scope/runtimeScope"

const isSame = (one, other) => JSON.stringify(one) === JSON.stringify(other)

export const usePearlTexts = (session) =>
  defineStore(`pearlTexts:${session}`, () => {
    const drafts = ref(readTexts(session))

    /** Whether this device holds everything the user is writing. */
    function draftsAreKept() {
      const kept = readTexts(session)
      return Object.entries(drafts.value).every(([key, draft]) => isSame(kept[key], draft))
    }

    /** Another window changed, saved or dropped a text: take that over where this one wrote nothing else. */
    function takeOver({ key: changed, oldValue }) {
      if (changed !== textsKey(session)) return
      const before = JSON.parse(oldValue || "{}")
      const now = readTexts(session)
      const own = Object.entries(drafts.value).filter(([key, text]) => !isSame(text, before[key]))
      drafts.value = { ...now, ...Object.fromEntries(own) }
    }
    window.addEventListener("storage", takeOver)
    onScopeDispose(() => window.removeEventListener("storage", takeOver))

    /** The text for the entry `key`, also one that came from another session of this device. */
    function keptDraft(key) {
      const kept = drafts.value[key] || readTexts(session)[key]
      if (kept && !drafts.value[key]) drafts.value = { ...drafts.value, [key]: kept }
      return kept
    }

    /** Change what the user writes for the entry `key`; `null` drops it. */
    function setDraft(key, patch) {
      const { [key]: before, ...others } = drafts.value
      const place = patch?.waits ? { place: getRuntimeScope() } : {}
      drafts.value = patch ? { ...others, [key]: { ...before, ...patch, ...place } } : others
      keepText(session, key, drafts.value[key])
    }

    return { drafts, draftsAreKept, keptDraft, setDraft }
  })()
