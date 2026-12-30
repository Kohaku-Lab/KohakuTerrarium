/**
 * Values the user had set for every page of theirs (a Gem or an outside agent did it for
 * them) show at once: theme, language, zoom, text size, notifications, whether messages
 * name the open file, and what the desktop app keeps itself. What modules of the page keep
 * of the settings and packages of the server becomes outdated when these change.
 */

import { onBeforeUnmount } from "vue"

import { hydrateAttentionPrefs } from "@/state/attention/attentionPrefs"
import { readTellsOpenFile } from "@/features/files/reference/tellsOpenFile"
import { onHostReady } from "@/platform/desktop/hostBridge"
import { syncDesktopChoices } from "@/platform/desktop/sharedChoices"
import { useLocaleStore } from "@/platform/i18n/locale"
import { onPrefsReplaced, refreshPrefs } from "@/platform/prefs/uiPrefs"
import { useThemeStore } from "@/platform/prefs/theme"
import { watchKind } from "@/platform/ws/serverChanges/feed"
import { outdateTables } from "@/platform/ws/serverChanges/tables"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"
import { loadSetup, setup } from "@/state/setup/state"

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
  useServerChanged(["settings", "packages"], () => {
    outdateTables()
    if (setup.view) void loadSetup()
  })
  onBeforeUnmount(() => ends.forEach((end) => end()))
}
