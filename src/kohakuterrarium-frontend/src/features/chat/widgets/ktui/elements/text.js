import { getActivePinia } from "pinia"

import { translate, useI18n } from "@/platform/i18n/i18n"

/** The app's translator; hosts without a Pinia store (package widgets, tests) get English. */
export function useKtUiText() {
  return getActivePinia() ? useI18n().t : (key, params) => translate("en", key, params)
}
