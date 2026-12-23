import { getActivePinia } from "pinia"
import { computed } from "vue"

import { useI18n } from "@/platform/i18n/i18n"

/** The language numbers of a chart are written in: the app's, or English where no store is installed. */
export function useChartLocale() {
  if (!getActivePinia()) return computed(() => "en")
  const { locale } = useI18n()
  return computed(() => locale?.value || "en")
}
