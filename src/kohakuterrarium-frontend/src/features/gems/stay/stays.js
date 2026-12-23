/** Whether a Gem keeps this KT, and how the desktop app then goes on without its window. */

import { computed, onScopeDispose, ref } from "vue"

import { useGemsStore } from "@/features/gems/store/gems"
import { desktopCapabilities, onHostReady } from "@/platform/desktop/hostBridge"
import { useShellSettings } from "@/platform/desktop/useShellSettings"
import { useHostsStore } from "@/platform/hosts/hosts"

/**
 * `lives`: whether a Gem lives here, ``null`` before it is known and for another server.
 * `way`: ``tray`` for an app with a tray, ``window`` for one that goes on unseen, else ``null``.
 */
export function useStays() {
  const gems = useGemsStore()
  const hosts = useHostsStore()
  const { settings } = useShellSettings()
  const unseen = ref(false)
  onScopeDispose(
    onHostReady(async () => (unseen.value = (await desktopCapabilities())?.staysForGem === true)),
  )
  const lives = computed(() => {
    // The Gems of another server need this app no longer than its window.
    if (hosts.activeHostId || !(gems.loaded || gems.missing)) return null
    return gems.gems.some((gem) => gem.state !== "elsewhere")
  })
  const way = computed(() => {
    if (hosts.activeHostId) return null
    // An older app does not know the setting.
    if (settings.value?.gemLives !== undefined) return "tray"
    return unseen.value ? "window" : null
  })
  return { lives, way }
}
