/**
 * What the configs of a session's creatures and its recipe say and KT cannot use, until the user
 * has read it: a note that was dismissed stays away in that session.
 */

import { computed, ref } from "vue"

import { inPageLanguage } from "@/platform/api/said"
import { readLocalJsonPref, writeLocalJsonPref } from "@/platform/prefs/uiPrefs"

const KEY = "kt.configNotes.read"
// Sessions whose dismissed notes are remembered, the latest ones.
const SESSIONS = 100

const here = ({ home_node: node }) => !node || node === "_host"
const readNotes = () => readLocalJsonPref(KEY, null) || {}

/**
 * `notes` holds `{ text, said, names, package }`, one for each text; `package` is the one of this
 * machine that a note is about, or "". `names` is empty for what the
 * recipe of the team says and for a text that names its creature. `dismiss()` takes them away.
 */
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
          package: here(creature) ? note.package || "" : "",
        }
        const named = note.of_recipe || note.text.includes(`creature '${creature.name}': `)
        if (!named && !one.names.includes(creature.name)) one.names.push(creature.name)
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
