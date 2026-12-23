import { getActivePinia } from "pinia"

import { translate, useI18n } from "@/platform/i18n/i18n"

/** `t` for a component that may be drawn where no store is installed; English there. */
export function useSharedT() {
  return getActivePinia() ? useI18n().t : (key, params) => translate("en", key, params)
}
