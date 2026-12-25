/** Prices of models from the server's table, each asked for once per page. */

import { reactive, watchEffect } from "vue"

import { settingsAPI } from "@/platform/api/api"

const known = reactive({})
// Those without an answer; the next one who needs prices asks for them again.
const failed = new Set()

function ask(model) {
  if (model in known || failed.has(model)) return
  known[model] = undefined
  settingsAPI.getModelPrice(model).then(
    (answer) => (known[model] = answer),
    () => {
      failed.add(model)
      delete known[model]
    },
  )
}

/**
 * A function from a model's selector to what the server says of its price:
 * `{price, subscription, read_on, source}`, or undefined until it answered.
 * `models` is a getter of the selectors that are shown.
 */
export function useModelPrices(models) {
  failed.clear()
  watchEffect(() => {
    for (const model of models()) if (model) ask(model)
  })
  return (model) => known[model]
}

/** Forget all answers. */
export function clearModelPrices() {
  failed.clear()
  for (const model of Object.keys(known)) delete known[model]
}
