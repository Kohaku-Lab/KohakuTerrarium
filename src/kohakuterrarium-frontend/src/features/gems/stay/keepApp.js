/** Tells the desktop app whether a Gem lives in it: the app then stays in the tray when its window closes. */

import { watch } from "vue"

import { useGemsStore } from "@/features/gems/store/gems"
import { useShellSettings } from "@/platform/desktop/useShellSettings"
import { useHostsStore } from "@/platform/hosts/hosts"

/** Begin to tell it; returns the function that ends it. */
export function startKeepingApp() {
  const gems = useGemsStore()
  const hosts = useHostsStore()
  const shell = useShellSettings()

  function tell() {
    // The Gems of another server need this app no longer than its window.
    if (hosts.activeHostId || !(gems.loaded || gems.missing)) return
    const told = shell.settings.value?.gemLives
    const lives = gems.gems.some((gem) => gem.state !== "elsewhere")
    // An older app does not know the setting.
    if (told !== undefined && told !== lives) void shell.patch({ gemLives: lives })
  }

  const stops = [
    watch(() => gems.gems, tell, { deep: 1 }),
    watch(() => shell.settings.value?.gemLives, tell, { immediate: true }),
  ]
  return () => stops.forEach((stop) => stop())
}
