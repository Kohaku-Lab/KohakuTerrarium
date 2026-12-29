<template>
  <div v-if="silent" ref="bar" class="kt-silent-bar fixed top-0 inset-x-0 z-50 px-3 py-1.5 kt-text-body text-center break-words border-b border-amber/40 text-warm-800 dark:text-warm-100" role="alert" data-test="server-silent">
    <span class="i-carbon-connection-signal-off inline-block align-[-2px] mr-1.5 text-amber" aria-hidden="true" />{{ t("remote.silent")
    }}<template v-if="startCommand"
      >{{ " " }}<span data-test="server-silent-start">{{ t("remote.silentStart", { command: startCommand }) }}</span></template
    ><template v-if="waiting.unsentCount.value"
      >{{ " " }}<b class="font-medium" data-test="server-silent-unsent">{{ t("remote.silentUnsent", { n: waiting.unsentCount.value }) }}</b></template
    >
    <OtherAddressButton />
    <button v-if="other" type="button" class="ml-2 min-h-8 px-2 rounded-md border-none bg-transparent kt-text-body font-medium text-iolite dark:text-iolite-light underline" data-test="server-silent-other" @click="other.go">{{ other.text }}</button>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import { backendState } from "@/features/shell/desktop/backendState"
import { useTopBar } from "@/design/dom/useTopBar"
import OtherAddressButton from "@/features/shell/macro/OtherAddressButton.vue"
import { useWaiting } from "@/features/waiting/useWaiting"
import { computersOf } from "@/features/accounts/hosts/places/useAppPlace"
import { inPhoneApp, onThisPhone, openComputer, openThisPhone } from "@/platform/device/phoneApp"
import { useHostsStore } from "@/platform/hosts/hosts"
import { appNotice } from "@/platform/desktop/vscode/app"
import { useI18n } from "@/platform/i18n/i18n"
import { addressClosed } from "@/platform/ws/addressClosed"
import { serverSilent } from "@/platform/ws/serverSilent"

/** Over every page while KT does not answer: what is shown is how it was before, and what the user said since waits. */
const { t } = useI18n()
const waiting = useWaiting()
const bar = ref(null)
useTopBar(bar)
/** In the app of a phone, the KT to go on with meanwhile: the phone's own, or that of a computer. */
const other = computed(() => {
  if (!inPhoneApp()) return null
  if (!onThisPhone()) return { text: t("appPlace.stay"), go: () => openThisPhone() }
  const [computer] = computersOf(useHostsStore())
  return computer ? { text: t("appPlace.go", { name: computer.name }), go: () => openComputer(computer) } : null
})
/** What starts the KT of this page again; the app of a phone starts its own by itself. */
const startCommand = computed(() => {
  if (onThisPhone()) return ""
  const { hostname, port } = new URL(useHostsStore().activeHost?.url || window.location.origin)
  const own = ["127.0.0.1", "localhost", "[::1]"].includes(hostname) && port && port !== "8001"
  return own ? `kt serve start --port ${port}` : "kt serve start"
})
// Each of these says more in its own place.
const silent = computed(() => serverSilent.value && !addressClosed.value && !backendState.value && appNotice.value !== "gone")
</script>

<style scoped>
.kt-silent-bar {
  background: color-mix(in srgb, var(--kg-mark-amber) 14%, var(--kg-card));
  padding-top: calc(0.375rem + env(safe-area-inset-top));
}
</style>
