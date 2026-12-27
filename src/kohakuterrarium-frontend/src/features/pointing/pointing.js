/**
 * Points at one control after the other, like the first steps of a game.
 *
 * A guide is a list of steps: `{control, text, done, unless, makes, place}`. `control` is a name of
 * `controls.js`; for `setting:NAME`, a part of the settings page, `place` says where. `done` says what ends the step: "click" on it, "filled" when something
 * was put in, "gone" when the control left the page, because something was chosen in it,
 * "did" when the page says so (`did`), or "next"; without it the usual end of that control
 * holds. A name that ends with ":" is met by every control of that kind. A step is left out when a control
 * of `unless` (a name or a list of names) is in view and its own is not, or as soon as the
 * control `makes`, of what the step is there to make, is in view, and one that only
 * opens the next step (not when it is only read, with "next") as soon as that is in view. While its control is not there yet, the
 * guide waits, or frames what has to be opened before it. Somebody who uses the control of
 * a later step is led on from there.
 * Nothing is pressed or filled in here, and what the user types is never read.
 */

import { computed, reactive } from "vue"

import { controlOf } from "@/features/pointing/controls"
import { openPlace } from "@/features/places/places"

export const DONE = ["click", "filled", "gone", "next", "did"]
const SETTING = "setting:"

const state = reactive({ steps: [], at: 0 })

/**
 * The guide shown last: its id when a manager made it, the `lesson` it is, if it is one, and
 * `ended`: "done" or "closed".
 */
export const guide = reactive({ id: "", lesson: "", ended: "" })

export const step = computed(() => state.steps[state.at] || null)
export const progress = computed(() => ({ at: state.at, of: state.steps.length }))

/** Every named control that can be seen and used now, as `[name, element]`. */
export function controlsInView() {
  const seen = [...document.querySelectorAll("[data-control]")].filter(
    (one) => one.getBoundingClientRect().width > 0 && !one.closest("[inert]"),
  )
  return seen.flatMap((one) =>
    [one.dataset.control, one.dataset.controlAs].filter(Boolean).map((name) => [name, one]),
  )
}

/** Whether the control `shown` is the one a step calls `name`. */
const isNamed = (shown, name) => shown === name || (name.endsWith(":") && shown.startsWith(name))

/** The control `name` where it can be seen; a tab in the background may have it too. */
export function elementOf(name) {
  if (name?.startsWith(SETTING)) return partOf(name.slice(SETTING.length))
  return controlsInView().find(([shown]) => isNamed(shown, name || " "))?.[1] || null
}

export const DIALOG = '[aria-modal="true"]'
export const FIELD = 'input, textarea, [contenteditable="true"]'

export const openDialogs = () =>
  [...document.querySelectorAll(DIALOG)].filter((one) => one.getBoundingClientRect().width > 0)
export const isDialogOpen = () => openDialogs().length > 0

/** Whether the user has written something in a field outside of `control`. */
export function isWriting(control = null) {
  const field = document.activeElement
  return Boolean(
    field?.matches(FIELD) && (field.value || field.textContent) && !control?.contains(field),
  )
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

/** Whether what the step is there to make is in view, also while its own control is. */
export const isMade = ({ makes }) => Boolean(makes && elementOf(makes))

/**
 * Whether something that is there makes the step unnecessary. `used` is the control of the
 * step before, which may still be leaving the page: a menu that closes.
 */
export function isPassed({ control, unless, reveals }, used = null) {
  const shown = elementOf(reveals)
  return Boolean(shown && shown !== used) || (!elementOf(control) && unless.some(elementOf))
}

/**
 * Begin a guide; false when a step names a control that no page has. The steps of a `lesson`
 * have `say`, the name of their text, in place of `text`, and may have `way`, that of the text
 * while something else has to be opened first.
 */
export function point(steps, id = "", lesson = "") {
  const whole = steps.map(complete)
  if (!whole.length || whole.includes(null)) return false
  state.steps = whole
  enter(
    Math.max(
      0,
      whole.findIndex((one) => !isPassed(one)),
    ),
  )
  Object.assign(guide, { id, lesson, ended: "" })
  go(null)
  return true
}

// The later steps whose controls were in view already when the step began.
let there = new Set()

function enter(at) {
  state.at = at
  there = new Set(state.steps.slice(at + 1).filter((one) => elementOf(one.control)))
}

/** A step with what `controls.json` knows of its control; null when it does not hold. */
function complete(step, i, steps) {
  const known = controlOf(step.control)
  const done = step.done || known?.done
  if (!known || !DONE.includes(done)) return null
  const opens = step.opens || (known.opens && done !== "next")
  const reveals = (opens && steps[i + 1]?.control) || ""
  return { ...step, done, unless: [step.unless || []].flat(), reveals }
}

/** The step is over: go on to the next one, or end after the last. */
export function next() {
  const from = placeOf(step.value)
  if (state.at + 1 >= state.steps.length) return close("done")
  enter(state.at + 1)
  go(from)
}

const placeOf = ({ control, place }) => place || controlOf(control).place

/** Whether `target` is in a control that a step calls `name`; for a kind, in any one of it. */
export function isOf(target, name) {
  const { control, controlAs } = target.closest?.("[data-control]")?.dataset || {}
  return [control, controlAs].filter(Boolean).some((shown) => isNamed(shown, name))
}

/** Go on from a later step whose control has `target`; false when none has it. */
export const skipTo = (target) => skipWhere((one) => isOf(target, one.control))

/** Go on from a later step whose control came into view during this one; false when none did. */
export const skipToView = () => skipWhere((one) => !there.has(one) && elementOf(one.control))

function skipWhere(fits) {
  const ahead = state.steps.findIndex((one, i) => i > state.at && fits(one))
  if (ahead > 0) enter(ahead)
  return ahead > 0
}

/** The user did what the control `name` is for: a line was drawn, a message sent. */
export function did(name) {
  if (step.value?.done === "did" && isNamed(name, step.value.control)) next()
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
