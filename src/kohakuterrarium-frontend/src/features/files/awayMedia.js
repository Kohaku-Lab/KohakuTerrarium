import { ref, watch } from "vue"

import { useClusterStore } from "@/state/machines/cluster"
import { fileErrorText, fileRefusal } from "@/platform/api/workspaceFiles"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * For a media resolver: `whyNot(url)` says why the server does not give a picture or video:
 * its machine is away or the file is gone, else "". `again` changes when a machine comes back.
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
    return ["away", "missing"].includes(refusal?.code) ? fileErrorText(refusal, t) : ""
  }
  return { whyNot, again }
}
