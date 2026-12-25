/** What Studio offers as the model of a creature, and how a config names it. */

/** What names `model` and no other: models of two providers may share a name. */
export function modelSelector(model) {
  return model.provider ? `${model.provider}/${model.name}` : model.name
}

/** `models` with those a key or a login is there for in front. */
export function usableFirst(models) {
  return [...models].sort((a, b) => Number(!!b.available) - Number(!!a.available))
}
