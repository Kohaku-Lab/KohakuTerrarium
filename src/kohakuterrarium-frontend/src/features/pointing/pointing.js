/**
 * Points at one control after the other, like the first steps of a game.
 *
 * A guide is a list of steps: `{control, text, done, unless}`. `control` is a name of
 * `controls.js`, `done` says what ends the step: "click" on it, "filled" when something
 * was put in, or "next". A step whose `unless` control is in the page already is left out.
 * Nothing is pressed or filled in here, and what the user types is never read.
 */

import { computed, reactive } from "vue"

import { controlOf } from "@/features/pointing/controls"
import { openPlace } from "@/features/shell/places/places"

export const DONE = ["click", "filled", "next"]

const state = reactive({ steps: [], at: 0 })

export const step = computed(() => state.steps[state.at] || null)
export const progress = computed(() => ({ at: state.at, of: state.steps.length }))

export const elementOf = (name) => document.querySelector(`[data-control="${CSS.escape(name)}"]`)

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

export function end() {
  Object.assign(state, { steps: [], at: 0 })
}

function go(from) {
  const { place } = controlOf(step.value.control)
  if (place !== from) openPlace(place.split("/"))
}
