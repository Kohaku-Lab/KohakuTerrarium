/** What a menu entry of a session sets in its marks, by the id of the entry. */
export const MARKS = {
  pin: { pinned: true },
  unpin: { pinned: false },
  hide: { hidden: true },
  unhide: { hidden: false },
}

/**
 * The entries to pin a session and to put it away, or to undo that: `[{ id, icon, text }]`
 * with `text` as a key. One that is `live` stays in sight until it has ended, and its entry says so.
 */
export function markEntries({ pinned, hidden, live }) {
  const away = live ? "marks.hideWhenEnded" : "lab.rail.projects.hide"
  return [
    pinned
      ? { id: "unpin", icon: "i-carbon-pin-filled", text: "lab.rail.projects.unpin" }
      : { id: "pin", icon: "i-carbon-pin", text: "lab.rail.projects.pin" },
    hidden
      ? { id: "unhide", icon: "i-carbon-view", text: "lab.rail.projects.unhide" }
      : { id: "hide", icon: "i-carbon-view-off", text: away },
  ]
}
