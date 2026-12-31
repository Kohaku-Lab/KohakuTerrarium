/** What stands in the place of a file that is being read. */

import { computed, shallowRef } from "vue"

import { formatBytes } from "@/design/format/bytes"
import { useI18n } from "@/platform/i18n/i18n"

/** `progress` takes how far the reading is, `{loaded, size}` in bytes, or null; `loadingText` says it. */
export function useLoadingText() {
  const { t } = useI18n()
  const progress = shallowRef(null)
  const loadingText = computed(() => {
    const { loaded, size } = progress.value || {}
    const said = t("chat.file.loading")
    return size ? `${said} ${formatBytes(loaded)} / ${formatBytes(size)}` : said
  })
  return { progress, loadingText }
}
