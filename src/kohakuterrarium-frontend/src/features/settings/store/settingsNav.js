/**
 * Which settings section is open. Shared so that anything in the app can open the settings tab
 * on a given section; the last choice is remembered on this device.
 */

import { ref } from "vue"

import { useTabsStore } from "@/features/shell/tabs/store/tabs"

const STORAGE_KEY = "kt.settings.section"
const DEFAULT_SECTION = "providers"
// A section that is loaded on its first use takes a moment.
const MAX_FRAMES = 180
const SHOWN_MS = 2400
const KEEP_MS = 150

function remembered() {
  try {
    return localStorage.getItem(STORAGE_KEY) || DEFAULT_SECTION
  } catch {
    return DEFAULT_SECTION
  }
}

export const activeSection = ref(remembered())

// Cards that a link of before may look for in another section, and a section that is one of them now.
const MOVED = {
  approvals: "runtime",
  "open-file": "runtime",
  "first-model": "providers",
  usage: "providers",
  logs: "storage",
  overlays: "appearance",
}

/** Where a link to `section` and `anchor` leads: a card that has moved is found in its section of now. */
export function whereIs(section, anchor = "") {
  if (section === "overlays") return { section: MOVED.overlays, anchor: "overlays" }
  return { section: MOVED[anchor] || section, anchor }
}

/** The card somebody was led to last, for a section that has to show the part it is in. */
export const askedAnchor = ref("")

let directOpen = false

/** Whether the section was opened on purpose from elsewhere (read once; a narrow screen then skips the list). */
export function consumeDirectOpen() {
  const value = directOpen
  directOpen = false
  return value
}

/** Let the next settings page that opens show its section, not the list. */
export function markDirectOpen() {
  directOpen = true
}

export function selectSection(id) {
  if (!id) return
  activeSection.value = id
  try {
    localStorage.setItem(STORAGE_KEY, id)
  } catch {
    /* storage unavailable: the choice only lasts for this session */
  }
}

/**
 * Draw a frame around the card somebody was led to, for a moment. Until then it stays in
 * its place while the cards above it are filled, unless the user moves the page.
 */
function markShown(card) {
  const again = setInterval(() => card.scrollIntoView({ block: "start" }), KEEP_MS)
  const moves = ["wheel", "touchstart", "pointerdown", "keydown"]
  const leave = () => {
    clearInterval(again)
    for (const name of moves) window.removeEventListener(name, leave, true)
  }
  for (const name of moves) window.addEventListener(name, leave, true)
  card.classList.add("kt-place-shown")
  setTimeout(() => {
    leave()
    card.classList.remove("kt-place-shown")
  }, SHOWN_MS)
}

/** Scroll to the card `anchor` once it has rendered, and mark a place there for a moment. */
export function revealAnchor(anchor) {
  let frames = 0
  const reveal = () => {
    const target =
      document.getElementById(anchor) ||
      document.querySelector(`[data-place=${JSON.stringify(anchor)}]`)
    if (target) {
      target.scrollIntoView({ block: "start" })
      if (target.dataset.place) markShown(target)
      return
    }
    frames += 1
    if (frames < MAX_FRAMES) requestAnimationFrame(reveal)
  }
  requestAnimationFrame(reveal)
}

/** Open the settings tab as it was left. */
export function openSettingsPage() {
  const tabs = useTabsStore()
  tabs.openTab({ kind: "settings", id: "settings" })
  tabs.activateTab("settings")
}

/**
 * Open the settings tab on ``id``, scrolling to ``anchor`` once it has rendered: the
 * ``data-place`` of a card, or the id of an element.
 */
export function openSettingsSection(id, { anchor: asked = "" } = {}) {
  const { section, anchor } = whereIs(id, asked)
  const tabs = useTabsStore()
  tabs.openTab({ kind: "settings", id: "settings", section })
  tabs.activateTab("settings")
  markDirectOpen()
  selectSection(section)
  leadTo(anchor)
}

/** Show the card `anchor` of the section that is open. */
export function leadTo(anchor) {
  askedAnchor.value = anchor
  if (anchor) revealAnchor(anchor)
}
