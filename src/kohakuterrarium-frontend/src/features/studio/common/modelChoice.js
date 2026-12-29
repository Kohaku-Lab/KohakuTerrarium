/** What Studio offers as the model of a creature, and how a config names it. */

import { parseSelector } from "@/features/models/named/selector"

/** What names `model` and no other: models of two providers may share a name. */
export function modelSelector(model) {
  return model.provider ? `${model.provider}/${model.name}` : model.name
}

/** Whether the model `selector` says itself how hard it thinks; the effort of the config has no part then. */
export function saysEffort(selector) {
  const { selections } = parseSelector(selector)
  return Boolean(selections.reasoning || selections.thinking)
}

/** `models` with those a key or a login is there for in front. */
export function usableFirst(models) {
  return [...models].sort((a, b) => Number(!!b.available) - Number(!!a.available))
}
