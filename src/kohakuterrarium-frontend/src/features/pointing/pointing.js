/**
 * Points at one control after the other, like the first steps of a game.
 *
 * A guide is a list of steps: `{control, text, done, unless, place}`. `control` is a name of
 * `controls.js`; for `setting:NAME`, a part of the settings page, `place` says where. `done` says what ends the step: "click" on it, "filled" when something
 * was put in, "gone" when the control left the page, because something was chosen in it, or
 * "next"; without it the usual end of that control holds. A step is left out when a control
 * of `unless` (a name or a list of names) is in view and its own is not, and one that only
 * opens the next step as soon as that is in view. While its control is not there yet, the
 * guide waits, or frames what has to be opened before it. Somebody who uses the control of
 * a later step is led on from there.
 * Nothing is pressed or filled in here, and what the user types is never read.
 */

import { computed, reactive } from "vue"

import { controlOf } from "@/features/pointing/controls"
import { openPlace } from "@/features/shell/places/places"

export const DONE = ["click", "filled", "gone", "next"]
const SETTING = "setting:"

const state = reactive({ steps: [], at: 0 })

/** The guide shown last: its id when a manager made it, and `ended`: "done" or "closed". */
export const guide = reactive({ id: "", ended: "" })

export const step = computed(() => state.steps[state.at] || null)
export const progress = computed(() => ({ at: state.at, of: state.steps.length }))

/** Every named control that can be seen now, as `[name, element]`. */
export function controlsInView() {
  const seen = [...document.querySelectorAll("[data-control]")].filter(
    (one) => one.getBoundingClientRect().width > 0,
  )
  return seen.flatMap((one) =>
    [one.dataset.control, one.dataset.controlAs].filter(Boolean).map((name) => [name, one]),
  )
}

/** The control `name` where it can be seen; a tab in the background may have it too. */
export function elementOf(name) {
  if (name?.startsWith(SETTING)) return partOf(name.slice(SETTING.length))
  return controlsInView().find(([known]) => known === name)?.[1] || null
}

/** The part of the settings page for one setting. */
function partOf(id) {
  const parts = document.querySelectorAll(`[data-place=${JSON.stringify(id)}]`)
  return [...parts].find((one) => one.getBoundingClientRect().width > 0) || null
}

// A tab that is chosen, a part that is unfolded.
const OPEN = '[aria-selected="true"], [aria-expanded="true"]'

/**
 * The control to frame for `name`: its own, or while that is not in the page the one that
 * has to be opened before, as `{element, first}`; null when neither is there, or when that
 * one is open and the control is still missing.
 */
export function wayTo(name) {
  const element = elementOf(name)
  if (element) return { element, first: false }
  const behind = controlOf(name)?.behind
  const way = behind && wayTo(behind.endsWith(":") ? behind + name.split(":")[1] : behind)
  return way && !way.element.matches(OPEN) ? { element: way.element, first: true } : null
}

/**
 * Whether something that is there makes the step unnecessary. `used` is the control of the
 * step before, which may still be leaving the page: a menu that closes.
 */
export function isPassed({ control, unless, reveals }, used = null) {
  const shown = elementOf(reveals)
  return Boolean(shown && shown !== used) || (!elementOf(control) && unless.some(elementOf))
}

/** Begin a guide; false when a step names a control that no page has. */
export function point(steps, id = "") {
  const whole = steps.map(complete)
  if (!whole.length || whole.includes(null)) return false
  Object.assign(state, { steps: whole, at: 0 })
  Object.assign(guide, { id, ended: "" })
  go(null)
  return true
}

/** A step with what `controls.json` knows of its control; null when it does not hold. */
function complete(step, i, steps) {
  const known = controlOf(step.control)
  const done = step.done || known?.done
  if (!known || !DONE.includes(done)) return null
  const reveals = (known.opens && steps[i + 1]?.control) || ""
  return { ...step, done, unless: [step.unless || []].flat(), reveals }
}

/** The step is over: go on to the next one, or end after the last. */
export function next() {
  const from = placeOf(step.value)
  if (state.at + 1 >= state.steps.length) return close("done")
  state.at += 1
  go(from)
}

const placeOf = ({ control, place }) => place || controlOf(control).place

/** Go on from a later step whose control has `target`; false when none has it. */
export function skipTo(target) {
  const { control, controlAs } = target.closest?.("[data-control]")?.dataset || {}
  const ahead = state.steps.findIndex(
    (one, i) => i > state.at && [control, controlAs].includes(one.control),
  )
  if (ahead > 0) state.at = ahead
  return ahead > 0
}

export const end = () => close("closed")

function close(how) {
  if (!step.value) return
  // Where it ended is told before it is forgotten.
  guide.ended = how
  state.steps = []
}

/**
 * Open the page of the step, unless its control is in view already or belongs to `from`.
 * The card is left out: settings would frame it, too, and hold it at the top.
 */
function go(from) {
  const { control } = step.value
  const place = placeOf(step.value)
  if (place !== from && !elementOf(control)) openPlace(place.split("/").slice(0, 2))
}
