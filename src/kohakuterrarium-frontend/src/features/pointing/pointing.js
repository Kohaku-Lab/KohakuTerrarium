/**
 * Points at one control after the other, like the first steps of a game.
 *
 * A guide is a list of steps: `{control, text, done, unless}`. `control` is a name of
 * `controls.js`, `done` says what ends the step: "click" on it, "filled" when something
 * was put in, or "next". A step is left out when a control of `unless` (a name or a list of
 * names) is in the page and its own is not. While its own is not there yet, the guide waits.
 * Somebody who uses the control of a later step is led on from there.
 * Nothing is pressed or filled in here, and what the user types is never read.
 */

import { computed, reactive } from "vue"

import { controlOf } from "@/features/pointing/controls"
import { openPlace } from "@/features/shell/places/places"

export const DONE = ["click", "filled", "next"]

const state = reactive({ steps: [], at: 0 })

export const step = computed(() => state.steps[state.at] || null)
export const progress = computed(() => ({ at: state.at, of: state.steps.length }))

/** The control `name` where it can be seen; a tab in the background may have it too. */
export function elementOf(name) {
  const isIt = (one) => one.dataset.control === name && one.getBoundingClientRect().width > 0
  return [...document.querySelectorAll("[data-control]")].find(isIt) || null
}

/** Whether something else is there that makes the step unnecessary. */
export const isPassed = ({ unless = [] }) => [unless].flat().some(elementOf)

/** Begin a guide; false when a step names a control that no page has. */
export function point(steps) {
  if (!steps.length || !steps.every((one) => controlOf(one.control) && DONE.includes(one.done)))
    return false
  Object.assign(state, { steps, at: 0 })
  go(null)
  return true
}

/** The step is over: go on to the next one, or end after the last. */
export function next() {
  const { control } = step.value
  state.at += 1
  if (step.value) go(controlOf(control).place)
}

/** Go on from a later step whose control has `target`; false when none has it. */
export function skipTo(target) {
  const name = target.closest?.("[data-control]")?.dataset.control
  const ahead = state.steps.findIndex((one, i) => i > state.at && one.control === name)
  if (ahead > 0) state.at = ahead
  return ahead > 0
}

export function end() {
  Object.assign(state, { steps: [], at: 0 })
}

/** Open the place of the step, unless its control is in view already or belongs to `from`. */
function go(from) {
  const { control } = step.value
  const { place } = controlOf(control)
  if (place !== from && !elementOf(control)) openPlace(place.split("/"))
}
