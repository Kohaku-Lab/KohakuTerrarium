<template>
  <div class="h-full flex flex-col overflow-hidden bg-warm-50 dark:bg-warm-950" data-test="popout-app">
    <div class="flex-1 min-h-0">
      <AuthGate>
        <AttachTab :tab="tab" />
      </AuthGate>
    </div>
    <ToastCenter />
  </div>
</template>

<script setup>
import { computed, onMounted, onScopeDispose } from "vue"

import AuthGate from "@/components/auth/AuthGate.vue"
import ToastCenter from "@/components/chrome/ToastCenter.vue"
import AttachTab from "@/components/shell/tabs/AttachTab.vue"
import { acquireScope, releaseScope } from "@/composables/useScope"
import { useWindowChrome } from "@/composables/useWindowChrome"
import { useDesktopPublisher } from "@/ext/desktopContext"
import { useWorkContext } from "@/ext/workContext"
import { ackPopoutWindow } from "@/utils/hostBridge"

/** One session shown alone in a native window; the shell opens it with `?kt_popout=<scope>`. */
const props = defineProps({
  scope: { type: String, required: true },
})
const sessionScope = props.scope
acquireScope(sessionScope)
onScopeDispose(() => releaseScope(sessionScope))

useDesktopPublisher(() => useWorkContext({ scope: props.scope, local: true, includeSpeech: true }))
useWindowChrome()
const tab = computed(() => ({ id: `popout:${props.scope}`, kind: "attach", target: props.scope }))

onMounted(() => {
  void ackPopoutWindow()
  document.title = "KohakuTerrarium"
})
</script>
