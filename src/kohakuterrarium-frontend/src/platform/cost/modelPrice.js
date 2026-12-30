/** Prices of models from the server's table, each asked for once until the tables change. */

import { reactive, ref, watchEffect } from "vue"

import { settingsAPI } from "@/platform/api/api"
import { tablesAge } from "@/platform/ws/serverChanges/tables"

const known = reactive({})
// Model → what `asOf()` was when it was asked for.
const asked = new Map()
// Those without an answer; the next one who needs prices asks for them again.
const failed = new Set()
const outdated = ref(0)
const asOf = () => `${tablesAge.value} ${outdated.value}`

function ask(model, now) {
  if (asked.get(model) === now) return
  asked.set(model, now)
  settingsAPI.getModelPrice(model).then(
    (answer) => asked.get(model) === now && (known[model] = answer),
    () => asked.get(model) === now && failed.add(model),
  )
}

function forgetFailed() {
  for (const model of failed) asked.delete(model)
  failed.clear()
}

/**
 * A function from a model's selector to what the server says of its price:
 * `{price, subscription, read_on, source}`, or undefined until it answered.
 * `models` is a getter of the selectors that are shown.
 */
export function useModelPrices(models) {
  forgetFailed()
  watchEffect(() => {
    const now = asOf()
    for (const model of models()) if (model) ask(model, now)
  })
  return (model) => known[model]
}

export function _resetModelPricesForTests() {
  asked.clear()
  failed.clear()
  for (const model of Object.keys(known)) delete known[model]
}

/** Ask again for what is shown; the answers so far stay until then. */
export function outdateModelPrices() {
  outdated.value++
}
