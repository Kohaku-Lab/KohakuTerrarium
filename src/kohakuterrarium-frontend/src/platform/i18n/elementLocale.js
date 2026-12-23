/** Give Element Plus its own words ("No data", "OK", the months) in the language of the page. */

import { localeContextKey, useGlobalConfig } from "element-plus"
import { computed, watch } from "vue"

import { useLocaleStore } from "@/platform/i18n/locale"
import { elementLocales } from "@/platform/i18n/locales"

/** Components read the injected language; message boxes, outside the app, the global one. */
export function installElementLocale(app) {
  const store = useLocaleStore()
  const locale = computed(() => elementLocales[store.locale])
  app.provide(localeContextKey, locale)
  const config = useGlobalConfig()
  watch(locale, (value) => (config.value = { ...config.value, locale: value }), {
    immediate: true,
  })
}
