import { modelName } from "./modelName"
import { useSavedModels } from "./useModelInventory"

/** `modelName` over the models of the host in use, for templates; read at the first name. */
export function useModelNames() {
  const { models, ensureLoaded } = useSavedModels()
  return (selector) => {
    if (selector) void ensureLoaded()
    return modelName(selector, models.value)
  }
}
