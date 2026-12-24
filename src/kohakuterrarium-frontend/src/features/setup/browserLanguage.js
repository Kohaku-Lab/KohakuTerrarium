/** The language of the browser becomes that of a KT whose first run is not over. */

import { watch } from "vue"

import { loadSetup, setup, unfinished } from "@/features/setup/state"
import { useAuthStore } from "@/platform/hosts/auth"
import { useHostsStore } from "@/platform/hosts/hosts"
import { spokenLocale } from "@/platform/i18n/browserLocale"
import { DEFAULT_LOCALE, LOCALE_PREF_KEY, useLocaleStore } from "@/platform/i18n/locale"
import { getHybridPref } from "@/platform/prefs/uiPrefs"

const isChosen = async () => (await getHybridPref(LOCALE_PREF_KEY)) != null

/** Choose the browser's language, unless one was chosen; whether that changed the page. */
export async function followBrowserLanguage() {
  if (await isChosen()) return false
  const store = useLocaleStore()
  const before = store.locale
  const wanted = spokenLocale()
  if (!wanted || (wanted === before && wanted === DEFAULT_LOCALE)) return false
  await store.setLocale(wanted)
  return wanted !== before
}

/** Do so on whatever page the first run begins, once its server answers. */
export function useBrowserLanguage() {
  const auth = useAuthStore()
  const hosts = useHostsStore()
  watch(
    () => [hosts.activeHostId, auth.ready && !auth.gate],
    async ([, isOpen]) => {
      if (!isOpen || (await isChosen())) return
      await loadSetup()
      if (unfinished(setup.view) && (await followBrowserLanguage())) await loadSetup()
    },
    { immediate: true },
  )
}
