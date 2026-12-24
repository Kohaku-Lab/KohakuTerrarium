/**
 * What the configs of a session's creatures say and KT cannot use, until the user
 * has read it: a note that was dismissed stays away in that session.
 */

import { computed, ref } from "vue"

import { inPageLanguage } from "@/platform/api/said"
import { readLocalJsonPref, writeLocalJsonPref } from "@/platform/prefs/uiPrefs"

const KEY = "kt.configNotes.read"
// Sessions whose dismissed notes are remembered, the latest ones.
const SESSIONS = 100

const readNotes = () => readLocalJsonPref(KEY, null) || {}

/** `notes` holds `{ text, said, names }`, one for each text; `dismiss()` takes them away. */
export function useConfigNotes(instance) {
  const read = ref(readNotes())

  const notes = computed(() => {
    const { id, creatures = [] } = instance.value || {}
    const gone = new Set(read.value[id])
    const found = new Map()
    for (const creature of creatures) {
      for (const note of creature.config_notes || []) {
        if (gone.has(note.text)) continue
        const one = found.get(note.text) || {
          text: note.text,
          said: inPageLanguage(note, "text"),
          names: [],
        }
        if (!one.names.includes(creature.name)) one.names.push(creature.name)
        found.set(note.text, one)
      }
    }
    return [...found.values()]
  })

  function dismiss() {
    const id = instance.value.id
    const { [id]: before = [], ...others } = readNotes()
    const kept = Object.entries(others).slice(1 - SESSIONS)
    kept.push([id, [...before, ...notes.value.map(({ text }) => text)]])
    read.value = Object.fromEntries(kept)
    writeLocalJsonPref(KEY, read.value)
  }

  return { notes, dismiss }
}
