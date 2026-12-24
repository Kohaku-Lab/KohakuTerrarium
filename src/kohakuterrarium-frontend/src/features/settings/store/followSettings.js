/**
 * Values the user had set for every page of theirs (a Gem or an outside agent did it for
 * them) show at once: theme, language, zoom, text size, notifications, whether messages
 * name the open file, and what the desktop app keeps itself.
 */

import { onBeforeUnmount } from "vue"

import { hydrateAttentionPrefs } from "@/features/attention/store/attentionPrefs"
import { readTellsOpenFile } from "@/features/session/model/files/reference/tellsOpenFile"
import { onHostReady } from "@/platform/desktop/hostBridge"
import { syncDesktopChoices } from "@/platform/desktop/sharedChoices"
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
      readTellsOpenFile()
      void syncDesktopChoices()
    }),
    onHostReady(() => void syncDesktopChoices()),
    watchKind("prefs", {
      watching: (same) => same || refreshPrefs(),
      changed: refreshPrefs,
      down: () => {},
    }),
  ]
  onBeforeUnmount(() => ends.forEach((end) => end()))
}
