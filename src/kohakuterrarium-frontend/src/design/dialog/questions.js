/**
 * The questions the first screen may ask over the page. They are used as Element Plus's own
 * `ElMessageBox`, which every other view imports itself; its code loads after that screen.
 * Where it does not come, `PlainQuestion.vue` asks instead, so that no press goes unanswered.
 */

import { h, render } from "vue"

import PlainQuestion from "@/design/dialog/PlainQuestion.vue"
import { alsoAhead } from "@/platform/pageVersion/lazyView"

const PATIENCE_MS = 2500

const load = () => import("@/design/dialog/elementQuestions").then((module) => module.default)
alsoAhead(load)

/** Element Plus's box, or null when it cannot load or takes too long. */
const box = () =>
  Promise.race([
    load().catch(() => null),
    new Promise((resolve) => setTimeout(resolve, PATIENCE_MS, null)),
  ])

/** Resolves and rejects as Element Plus's box does. */
function askPlainly(field, message, title, options) {
  const place = document.body.appendChild(document.createElement("div"))
  return new Promise((resolve, reject) => {
    function onAnswer(answer) {
      render(null, place)
      place.remove()
      if (!answer) reject("cancel")
      else resolve(field ? { value: answer.value, action: "confirm" } : "confirm")
    }
    render(h(PlainQuestion, { field, message, title, options, onAnswer }), place)
  })
}

const ask = (kind) => async (message, title, options) => {
  const loaded = await box()
  return loaded
    ? loaded[kind](message, title, options)
    : askPlainly(kind === "prompt", message, title, options)
}

export const ElMessageBox = { confirm: ask("confirm"), prompt: ask("prompt") }
