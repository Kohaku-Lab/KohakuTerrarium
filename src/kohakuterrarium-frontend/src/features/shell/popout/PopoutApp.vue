<template>
  <div class="h-full flex flex-col overflow-hidden bg-warm-50 dark:bg-warm-950" data-test="popout-app">
    <div class="flex-1 min-h-0">
      <AuthGate follows>
        <AttachTab :tab="tab" />
      </AuthGate>
    </div>
    <DesktopBackendBanner tells-only />
    <ServerSilentBar tells-only />
    <ToastCenter />
  </div>
</template>

<script setup>
import { computed, onMounted, onScopeDispose } from "vue"

import AuthGate from "@/features/accounts/auth/AuthGate.vue"
import ToastCenter from "@/features/attention/ToastCenter.vue"
import { useFollowSettings } from "@/features/settings/store/followSettings"
import DesktopBackendBanner from "@/features/shell/desktop/DesktopBackendBanner.vue"
import ServerSilentBar from "@/features/shell/macro/ServerSilentBar.vue"
import AttachTab from "@/features/shell/tabs/kinds/session/AttachTab.vue"
import { acquireScope, releaseScope } from "@/platform/scope/useScope"
import { useWindowChrome } from "@/platform/desktop/useWindowChrome"
import { useDesktopPublisher } from "@/ext/host/work/desktopContext"
import { useWorkContext } from "@/ext/host/work/workContext"
import { ackPopoutWindow, returnPopoutWindow } from "@/platform/desktop/hostBridge"
import { useCloseKey } from "@/platform/keyboard/keys/closeKey"

/** One session shown alone in a native window; the shell opens it with `?kt_popout=<scope>`. */
const props = defineProps({
  scope: { type: String, required: true },
})
const sessionScope = props.scope
acquireScope(sessionScope)
onScopeDispose(() => releaseScope(sessionScope))

useDesktopPublisher(() => useWorkContext({ scope: props.scope, local: true, includeSpeech: true }))
useWindowChrome()
useFollowSettings()
useCloseKey(() => void returnPopoutWindow(true))
const tab = computed(() => ({ id: `popout:${props.scope}`, kind: "attach", target: props.scope }))

onMounted(() => {
  void ackPopoutWindow()
  document.title = "KohakuTerrarium"
})
</script>
