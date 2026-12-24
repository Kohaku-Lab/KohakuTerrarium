import { ref, watch } from "vue"

import { useClusterStore } from "@/features/cluster/store/cluster"
import { fileErrorText, fileRefusal } from "@/platform/api/workspaceFiles"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * For a media resolver: `whyNot(url)` says why a picture or video of the server did
 * not load when its machine is away, else "". `again` changes when a machine comes back.
 */
export function useAwayMedia() {
  const { t } = useI18n()
  const cluster = useClusterStore()
  const again = ref(0)
  watch(
    () => cluster.connected,
    (now, before) => {
      if (before && now?.some((machine) => !before.includes(machine))) again.value += 1
    },
  )
  async function whyNot(url) {
    if (!url?.startsWith("/api/")) return ""
    const refusal = await fileRefusal(url)
    return refusal?.code === "away" ? fileErrorText(refusal, t) : ""
  }
  return { whyNot, again }
}
