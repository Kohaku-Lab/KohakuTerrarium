/**
 * Values the user had set for every page of theirs (a Gem or an outside agent did it for
 * them) show at once: theme, language, zoom, text size, notifications.
 */

import { onBeforeUnmount } from "vue"

import { hydrateAttentionPrefs } from "@/features/attention/store/attentionPrefs"
import { useLocaleStore } from "@/platform/i18n/locale"
import { onPrefsReplaced, refreshPrefs } from "@/platform/prefs/uiPrefs"
import { useThemeStore } from "@/platform/theme/theme"
import { watchKind } from "@/platform/ws/serverChanges/feed"

export function useFollowSettings() {
  const theme = useThemeStore()
  const locale = useLocaleStore()
  const ends = [
    onPrefsReplaced(() => {
      theme.readAgain()
      locale.init()
      hydrateAttentionPrefs()
    }),
    watchKind("prefs", { watching: refreshPrefs, changed: refreshPrefs, down: () => {} }),
  ]
  onBeforeUnmount(() => ends.forEach((end) => end()))
}
