/**
 * What the server tells of the part that is open, and writing it. Its code, and the text
 * that stands in a file, are written at once; what the config says of it is changed in the
 * creature, whose page saves by itself.
 */

import { computed, ref, shallowRef, watch } from "vue"

import { useDesign } from "@/features/studio/design/useDesign"
import { raiseAPI } from "@/features/studio/store/api"
import { registerUnsaved } from "@/platform/pageVersion/unsavedWork"

/**
 * `row()` is the part as `madeOf` gives it, `entry` its kind in the config, "skill" for a
 * skill. It belongs to the creature that is open now, also when the last text is written
 * while the page goes to another one.
 */
export function usePart(row, entry) {
  const { creature, place, raised } = useDesign()
  const [whose, id] = [place.value, row().name]
  /** The answer of the server, null until it is there. */
  const part = shallowRef(null)
  const error = ref("")
  const busy = ref(false)
  /** The code as it is typed, null while it is as the file says. */
  const typed = ref(null)
  let asked = 0

  const source = computed(() => part.value?.module?.raw_source ?? "")
  registerUnsaved("studio-part-code", () => typed.value !== null)

  async function load() {
    const mine = ++asked
    try {
      const found = await raiseAPI.part(whose.at, entry, id)
      if (mine !== asked) return
      part.value = found
      error.value = ""
    } catch (err) {
      if (mine === asked) error.value = err?.message || String(err)
    }
  }
  watch([() => raised.state.value?.files, () => creature.saved], load, { immediate: true })

  let last = Promise.resolve(true)
  /** Write `change` into the files, one after the other; whether that worked. */
  function send(change) {
    last = last.then(async () => {
      busy.value = true
      error.value = ""
      try {
        const found = await raiseAPI.writePart(whose.at, entry, id, change)
        asked += 1
        part.value = found
        void raised.look()
        return true
      } catch (err) {
        error.value = err?.message || String(err)
        return false
      } finally {
        busy.value = false
      }
    })
    return last
  }

  function type(text) {
    typed.value = text === source.value ? null : text
  }
  async function saveCode() {
    const text = typed.value
    if (text === null) return true
    const written = await send({ source: text })
    if (written && typed.value === text) typed.value = null
    return written
  }
  /** Fields of the form of its code, `{description, …}`, into the code. */
  const write = async (change) => (await saveCode()) && send(change)

  /** Say `values` in its entry in the config, which it gets when it has none yet. */
  function say(values) {
    if (!row().entry) creature.addModule(entry, row().name)
    for (const [key, value] of Object.entries(values))
      creature.patchEntry(entry, row().name, key, value)
  }

  /** Whatever was changed here is in the files; whether that worked. A failure is told once. */
  async function settled() {
    await saveCode()
    const written = await last
    last = Promise.resolve(true)
    return written && (await raised.save())
  }

  return { part, error, busy, source, typed, type, saveCode, load, write, say, settled }
}
