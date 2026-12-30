/**
 * Recordings that are not written down yet, one for each conversation, so that neither a
 * service that fails nor a page that reloads loses what was said. They stay on this device.
 */

const NAME = "kt-voice"
const STORE = "recordings"
const WEEK_MS = 7 * 24 * 3600 * 1000

let opening = null
function open() {
  opening ??= new Promise((resolve, reject) => {
    const asked = indexedDB.open(NAME, 1)
    asked.onupgradeneeded = () => asked.result.createObjectStore(STORE)
    asked.onsuccess = () => resolve(asked.result)
    asked.onerror = () => reject(asked.error)
  })
  opening.catch(() => (opening = null))
  return opening
}

/** Run `work(store)`; null where the browser keeps nothing, as in some private windows. */
async function within(mode, work) {
  try {
    const store = (await open()).transaction(STORE, mode).objectStore(STORE)
    const asked = work(store)
    // Only then does it hold when the page goes at once.
    await new Promise((resolve, reject) => {
      store.transaction.oncomplete = resolve
      store.transaction.onabort = () => reject(store.transaction.error)
    })
    return asked?.result ?? null
  } catch {
    return null
  }
}

/** Keep `{ samples, ... }` for the conversation `place`; tells the time it is known by. A record over a week old goes. */
export async function keepRecording(place, recording) {
  const at = (recording.at ??= Date.now())
  await within("readwrite", (store) => {
    const asked = store.openCursor()
    asked.addEventListener("success", () => {
      const cursor = asked.result
      if (!cursor) return
      if (Date.now() - cursor.value.at > WEEK_MS) cursor.delete()
      cursor.continue()
    })
    return store.put({ ...recording, at }, place)
  })
  return at
}

export const keptRecording = (place) => within("readonly", (store) => store.get(place))

/** Delete the recording of `place` when it is the one made at `at`; one kept meanwhile stays. */
export const dropRecording = (place, at) => {
  if (at == null) return Promise.resolve(null)
  return within("readwrite", (store) => {
    const asked = store.get(place)
    asked.addEventListener("success", () => {
      const stored = asked.result
      if (stored && stored.at === at) store.delete(place)
    })
    return asked
  })
}

/** Delete all of them, as when somebody logs out. */
export const dropRecordings = () => within("readwrite", (store) => store.clear())
