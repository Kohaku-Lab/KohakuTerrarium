<template>
  <div v-if="silent" ref="bar" class="kt-silent-bar fixed top-0 inset-x-0 z-50 px-3 py-1.5 kt-text-body text-center break-words border-b border-amber/40 text-warm-800 dark:text-warm-100" role="alert" data-test="server-silent">
    <span class="i-carbon-connection-signal-off inline-block align-[-2px] mr-1.5 text-amber" aria-hidden="true" />{{ says
    }}<template v-if="wayOn"
      >{{ " " }}<span data-test="server-silent-start">{{ wayOn }}</span></template
    ><template v-if="unsentCount"
      >{{ " " }}<b class="font-medium" data-test="server-silent-unsent">{{ t("remote.silentUnsent", { n: unsentCount }) }}</b></template
    >
    <template v-if="inApp && !failed && !tellsOnly">
      <button type="button" class="ml-2 px-3 py-0.5 rounded-md bg-iolite text-white font-medium hover:bg-iolite-shadow disabled:opacity-60" :disabled="opening" data-test="page-again" @click="reload">{{ losing ? t("update.reloadAnyway") : t("update.reload") }}</button>
      <button v-if="losing" type="button" class="ml-1 px-2 py-0.5 rounded-md text-warm-700 dark:text-warm-200 hover:bg-amber/15 transition-colors" @click="stay">{{ t("update.stay") }}</button>
    </template>
    <OtherAddressButton />
    <button v-if="other" type="button" class="ml-2 min-h-8 px-2 rounded-md border-none bg-transparent kt-text-body font-medium text-iolite dark:text-iolite-light underline" data-test="server-silent-other" @click="other.go">{{ other.text }}</button>
  </div>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import { backendState } from "@/features/shell/desktop/backendState"
import { useTopBar } from "@/design/dom/useTopBar"
import OtherAddressButton from "@/features/shell/macro/OtherAddressButton.vue"
import { computersOf } from "@/features/accounts/hosts/places/useAppPlace"
import { inPhoneApp, onThisPhone, openComputer, openThisPhone } from "@/platform/device/phoneApp"
import { useHostsStore } from "@/platform/hosts/hosts"
import { hasDesktopHost, openPageAgain } from "@/platform/desktop/hostBridge"
import { useReload } from "@/platform/pageVersion/useReload"
import { appNotice } from "@/platform/desktop/vscode/app"
import { useI18n } from "@/platform/i18n/i18n"
import { addressClosed } from "@/platform/ws/addressClosed"
import { pageShutOut, serverSilent } from "@/platform/ws/serverSilent"
import { unsentCount } from "@/state/waiting/unsent"

/** `tellsOnly`: in a window that may not start the backend, which the main window does. */
defineProps({ tellsOnly: { type: Boolean, default: false } })
/** Over every page while KT does not answer: what is shown is how it was before, and what the user said since waits. */
const { t } = useI18n()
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
/** The window of an app is loaded anew by its shell; a page in the browser goes on once `kt web` was run. */
const inApp = computed(() => pageShutOut.value && hasDesktopHost())
const opening = ref(false)
const failed = ref(false)
const { losing, reload, stay } = useReload(async () => {
  opening.value = true
  failed.value = !(await openPageAgain())
  opening.value = false
  stay()
})
watch(pageShutOut, () => {
  failed.value = false
  stay()
})
const says = computed(() => {
  if (!pageShutOut.value) return t("remote.silent")
  return losing.value ? t("update.unsaved", { what: losing.value }) : t("remote.startedAgain")
})
const wayOn = computed(() => {
  if (!pageShutOut.value) return startCommand.value && t("remote.silentStart", { command: startCommand.value })
  if (!inApp.value) return t("remote.startedAgainRun", { command: "kt web" })
  return failed.value ? t("remote.startedAgainByHand") : ""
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
