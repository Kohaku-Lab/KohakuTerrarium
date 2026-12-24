/** What lies outside the visible part of a strip of tabs. */

/**
 * The most urgent mark among the tabs cut off on each side: "waits", "unread"
 * or "". `boxes` are `{ left, right }` of the tabs, in the strip's own scroll
 * coordinates, `view` its visible part.
 */
export function hiddenMarks(tabs, boxes, view) {
  const marks = { left: "", right: "" }
  tabs.forEach((tab, i) => {
    const box = boxes[i]
    if (!box) return
    const middle = (box.left + box.right) / 2
    const side = middle < view.left ? "left" : middle > view.right ? "right" : ""
    if (!side) return
    if (tab.waits) marks[side] = "waits"
    else if (tab.unread && !marks[side]) marks[side] = "unread"
  })
  return marks
}
