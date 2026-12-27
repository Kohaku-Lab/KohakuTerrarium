/** How a folder grows out of its button and shrinks back into it. */

import { ownRect } from "@/platform/device/pageZoom"

const MS = 200
const CURVE = "cubic-bezier(0.2, 0.7, 0.2, 1)"

const isStill = () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches
const rectOf = (el) => ownRect(el.getBoundingClientRect())
const middleOf = ({ left, right, top, bottom }) => [(left + right) / 2, (top + bottom) / 2]

/** From the place and size of `tiny` to its own; `lift` is how far the panel itself starts lower. */
function travel(sign, tiny, lift) {
  const [from, to] = [rectOf(tiny), rectOf(sign)]
  const [x, y] = middleOf(from)
  const [ownX, ownY] = middleOf(to)
  const size = (from.right - from.left) / (to.right - to.left || 1)
  return { transform: `translate(${x - ownX}px, ${y - ownY - lift}px) scale(${size})` }
}

/**
 * Lets the panel of the open folder `el` grow out of `tile`, or with `back` shrink into it. What
 * stands small in the tile as `data-tiny`, with the id of a field, goes to the sign of that field.
 * Resolves at its end; at once where nothing shall move.
 */
export async function grow(el, tile, { back = false } = {}) {
  const panel = el.querySelector(".kt-folder__panel")
  if (!tile || !panel?.animate || isStill()) return
  const [from, to] = [rectOf(tile), rectOf(panel)]
  const lift = from.bottom - to.bottom
  const sides = [
    to.bottom - to.top - (from.bottom - from.top),
    to.right - from.right,
    0,
    from.left - to.left,
  ]
  const tinies = new Map([...tile.querySelectorAll("[data-tiny]")].map((e) => [e.dataset.tiny, e]))
  const steps = [
    [el.querySelector(".kt-folder__beside"), [{ opacity: 0 }, { opacity: 1 }]],
    [
      panel,
      [
        {
          transform: `translateY(${lift}px)`,
          clipPath: `inset(${sides.map((side) => `${Math.max(0, side)}px`).join(" ")} round 11px)`,
        },
        { transform: "none", clipPath: "inset(0px 0px 0px 0px round 16px)" },
      ],
    ],
  ]
  for (const field of panel.querySelectorAll(".kt-folder__field")) {
    const { backgroundColor, borderColor } = getComputedStyle(field)
    const bare = { backgroundColor: "transparent", borderColor: "transparent" }
    steps.push([field, [bare, { backgroundColor, borderColor }]])
    const sign = field.querySelector(".kt-folder__sign > *")
    const tiny = tinies.get(field.dataset.test)
    if (sign && tiny) steps.push([sign, [travel(sign, tiny, lift), { transform: "none" }]])
    else if (sign) steps.push([sign, [{ opacity: 0 }, { opacity: 1 }]])
  }
  for (const words of panel.querySelectorAll("h3, .kt-folder__name, .kt-folder__value"))
    steps.push([words, [{ opacity: 0 }, { opacity: 0, offset: 0.3 }, { opacity: 1 }]])
  const timing = {
    duration: MS,
    easing: CURVE,
    direction: back ? "reverse" : "normal",
    fill: "both",
  }
  const moves = steps.map(([part, frames]) => part.animate(frames, timing))
  await Promise.all(moves.map((move) => move.finished)).catch(() => {})
  if (!back) for (const move of moves) move.cancel()
}

/** Ends what still moves in `el`, which then stands as it is. */
export function settle(el) {
  for (const move of el.getAnimations?.({ subtree: true }) || [])
    if (!("animationName" in move)) move.cancel()
}
