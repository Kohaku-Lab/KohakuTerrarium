/** What a screen reader says of its own accord: each text once, in two hidden lines of the page. */

/** A line that is filled at the moment it appears is not read. */
const FILL_MS = 80
/** Whoever reads the page later does not meet what was said before. */
const CLEAR_MS = 10000

const lines = {}

function line(role) {
  if (lines[role]?.el.isConnected) return lines[role]
  const el = document.createElement("div")
  el.className = "sr-only"
  el.setAttribute("role", role)
  el.dataset.test = `said-${role}`
  document.body.append(el)
  return (lines[role] = { el, waits: [], timer: 0, clears: 0 })
}

/** Say `text` after what is being said, or at once when it is `urgent`. */
export function say(text, { urgent = false } = {}) {
  if (!text) return
  const said = line(urgent ? "alert" : "status")
  said.waits.push(text)
  if (said.timer) return
  said.el.textContent = ""
  said.timer = setTimeout(() => {
    said.el.textContent = said.waits.join("\n")
    said.waits = []
    said.timer = 0
    clearTimeout(said.clears)
    said.clears = setTimeout(() => (said.el.textContent = ""), CLEAR_MS)
  }, FILL_MS)
}
