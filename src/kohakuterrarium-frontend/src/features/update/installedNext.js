import { computed, ref, watch } from "vue"
import { ElMessage } from "element-plus"

import { appUpdateAPI } from "@/features/update/appUpdateApi"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { hostSupports, restartBackend } from "@/platform/desktop/hostBridge"
import { useHostsStore } from "@/platform/hosts/hosts"
import { serverSilent } from "@/platform/ws/serverSilent"
import { useNodeProcessStore } from "@/state/machines/nodeProcess"

/**
 * The KT that was installed, or went, in the place of the one that runs (`replaced`), and how
 * this page can start it: `restart` is null where it cannot, `asking` true once it was asked to.
 */
export function useInstalledNext() {
  const node = useNodeProcessStore()
  const asking = ref(false)
  const replaced = computed(() => node.replaced)

  const start = computed(() => {
    if (!replaced.value?.version) return null
    // The app restarts its own server, not the one of another host.
    if (hostSupports("restart_backend") && !useHostsStore().activeHost) return restartBackend
    return replaced.value.restarts ? appUpdateAPI.restart : null
  })

  async function act() {
    asking.value = true
    try {
      await start.value()
    } catch (err) {
      asking.value = false
      ElMessage.error(apiErrorDetail(err))
    }
  }

  // The server that answers next is another one.
  watch([() => replaced.value?.version, serverSilent], () => (asking.value = false))

  return { replaced, asking, restart: computed(() => (start.value ? act : null)) }
}
