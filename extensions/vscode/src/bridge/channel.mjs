/** What the page and the extension say to each other: plain objects with their kind in `kt`. */

export function createChannel(editor, view = window) {
  const heard = new Map()
  let last = 0

  view.addEventListener('message', (event) => {
    const message = event.data
    // Frames with apps of creatures have an origin of their own.
    if (event.origin !== view.location.origin) return
    if (!message || !heard.has(message.kt)) return
    event.stopImmediatePropagation()
    for (const listener of [...heard.get(message.kt)]) listener(message)
  })

  const channel = {
    newId: () => ++last,
    tell: (kt, fields = {}) => editor.postMessage({ ...fields, kt }),
    /** Call `listener` for every message of the kind `kt`; returns the function that stops it. */
    on(kt, listener) {
      if (!heard.has(kt)) heard.set(kt, new Set())
      heard.get(kt).add(listener)
      return () => heard.get(kt).delete(listener)
    },
    /** Tell something and wait for its answer. */
    ask(kt, fields = {}) {
      const id = channel.newId()
      return new Promise((resolve) => {
        const stop = channel.on('answer', (message) => {
          if (message.id !== id) return
          stop()
          resolve(message.value)
        })
        channel.tell(kt, { ...fields, id })
      })
    },
  }
  return channel
}
