<template>
  <UpdateProgressWindow v-if="used" />
</template>

<script setup>
import { onBeforeUnmount, onMounted } from "vue"

import { useOnce } from "@/design/dom/useOnce"
import { useUpdateProgressStore } from "@/features/shell/update/store/updateProgress"
import { configAPI } from "@/platform/api/api"
import { lazyView } from "@/platform/pageVersion/lazyView"
import { SERVER_BACK } from "@/platform/pageVersion/pageVersion"

/** The window of a software update, over whatever page is open. It loads with the first update. */
const UpdateProgressWindow = lazyView(() => import("@/features/shell/update/UpdateProgressWindow.vue"), { prefetch: false })

const progress = useUpdateProgressStore()
const used = useOnce(() => progress.open)

/** Once the new KT answers, nobody has to start it again. */
async function leaveWhenStarted() {
  if (!progress.open || progress.status !== "ok") return
  const running = await configAPI.getDiagnostics().catch(() => null)
  if (running && running.version === progress.version) progress.open = false
}
onMounted(() => window.addEventListener(SERVER_BACK, leaveWhenStarted))
onBeforeUnmount(() => window.removeEventListener(SERVER_BACK, leaveWhenStarted))
</script>
