/**
 * What a grip that is dragged is for the keys and for a screen reader, as attributes for
 * `v-bind`; its name is given beside them. The arrows move it as the pointer does, Home and
 * End go to its bounds, Enter back to the usual size.
 */

const STEP = 16

/** The keys that make smaller and larger, by the side the pointer pulls it to for more. */
const WAYS = {
  right: ["ArrowLeft", "ArrowRight"],
  left: ["ArrowRight", "ArrowLeft"],
  down: ["ArrowUp", "ArrowDown"],
}

/** Calls what `actions` has for the pressed key, and keeps the key from everything else. */
function onKeys(actions) {
  return (event) => {
    if (event.target !== event.currentTarget || event.ctrlKey || event.altKey || event.metaKey)
      return
    const act = actions[event.key]
    if (!act) return
    event.preventDefault()
    event.stopPropagation()
    act()
  }
}

/** A grip along one side. `set` takes the new size, which stays within `min` and `max`. */
export function sideGrip({ now, min, max, grows = "right", step = STEP, set, reset }) {
  const [less, more] = WAYS[grows]
  const to = (size) => () => set(Math.max(min, Math.min(max, size)))
  return {
    role: "separator",
    tabindex: 0,
    "aria-orientation": grows === "down" ? "horizontal" : "vertical",
    "aria-valuenow": Math.round(now),
    "aria-valuemin": Math.round(min),
    "aria-valuemax": Math.round(max),
    style: { touchAction: "none" },
    onKeydown: onKeys({
      [less]: to(now - step),
      [more]: to(now + step),
      Home: to(min),
      End: to(max),
      Enter: reset,
    }),
  }
}

/** A grip at the lower right corner: `now`, `min` and `max` are `{ width, height }`, and so is what `set` gets. */
export function cornerGrip({ now, min, max, set, reset }) {
  const by = (width, height) => () =>
    set({
      width: Math.max(min.width, Math.min(max.width, now.width + width)),
      height: Math.max(min.height, Math.min(max.height, now.height + height)),
    })
  return {
    role: "separator",
    tabindex: 0,
    "aria-valuenow": Math.round(now.width),
    "aria-valuemin": Math.round(min.width),
    "aria-valuemax": Math.round(max.width),
    "aria-valuetext": `${Math.round(now.width)} × ${Math.round(now.height)}`,
    onKeydown: onKeys({
      ArrowLeft: by(-STEP, 0),
      ArrowRight: by(STEP, 0),
      ArrowUp: by(0, -STEP),
      ArrowDown: by(0, STEP),
      Home: () => set(min),
      End: () => set(max),
      Enter: reset,
    }),
  }
}

/** Something the arrows move about: `move` gets the way in px, `reset` puts it back. */
export const placeGrip = ({ move, reset }) => ({
  role: "button",
  tabindex: 0,
  onKeydown: onKeys({
    ArrowLeft: () => move(-STEP, 0),
    ArrowRight: () => move(STEP, 0),
    ArrowUp: () => move(0, -STEP),
    ArrowDown: () => move(0, STEP),
    Enter: reset,
  }),
})
