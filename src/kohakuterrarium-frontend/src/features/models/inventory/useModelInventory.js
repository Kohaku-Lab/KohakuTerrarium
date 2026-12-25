import { useHostsStore } from "@/platform/hosts/hosts"
import { settingsAPI } from "@/platform/api/api"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

import {
  MODEL_INVENTORY_FRESH_MS,
  _resetModelInventoryForTests,
  createModelInventory,
} from "./modelInventory"

// Dashboard binding of the one host-neutral inventory: the cache key is the
// active host, so switching hosts invalidates the directory instead of leaking
// the previous host's models. The Extension binds the same factory to its own
// session/ready ownership key through the public seam.
export { MODEL_INVENTORY_FRESH_MS, _resetModelInventoryForTests }

export function useModelInventory() {
  return { ...useSavedModels(), catalog: settingsAPI }
}

/** The saved models of the host in use, as they are now, without the lists of the providers. */
export function useSavedModels() {
  const hosts = useHostsStore()
  const inventory = createModelInventory({
    getHostKey: () => hosts.activeHostId || "_same_origin",
  })
  useServerChanged(["settings", "packages"], () => inventory.hasLoaded.value && inventory.refresh())
  return inventory
}
