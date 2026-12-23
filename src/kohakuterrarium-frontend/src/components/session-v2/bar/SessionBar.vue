<template>
  <header class="kt-v2-chrome shrink-0 h-11 flex items-end gap-3 px-3">
    <div class="self-center flex items-center gap-2 min-w-0 max-w-56">
      <span class="w-3.5 shrink-0 flex justify-center text-sm"><CreatureMark :state="state" /></span>
      <InlineName class="text-sm font-semibold text-warm-800 dark:text-warm-100 truncate" :title="name" :value="name" :disabled="!sessionTitle.canRename.value" :rename="sessionTitle.rename" />
    </div>
    <TabSwitcher />
    <div class="self-center flex-1 min-w-0 flex items-center gap-3 overflow-hidden text-xs text-warm-500" data-test="session-bar-items"><WaitingLine v-if="ctx.tab.value !== 'chat'" :asks="asks" class="max-w-80" @pick="answer" /><StatusItems side="left" /><span class="flex-1" /><StatusItems side="right" /></div>
    <button v-if="!away" class="self-center w-7 h-7 flex items-center justify-center rounded-md text-warm-500 hover:text-coral hover:bg-coral/10" :title="t('stop')" data-test="v2-stop" @click="$emit('stop')"><span class="i-carbon-stop-filled-alt" /></button>
  </header>
</template>

<script setup>
import { computed } from "vue"

import CreatureMark from "@/components/common/CreatureMark.vue"
import InlineName from "@/components/common/InlineName.vue"
import { useSessionTitle } from "@/composables/useSessionTitle"
import TabSwitcher from "@/components/session-v2/bar/TabSwitcher.vue"
import { useSessionV2 } from "@/components/session-v2/model/sessionContext"
import { creatureState, isSessionBusy } from "@/components/session-v2/model/sessionModel"
import WaitingLine from "@/components/shell/WaitingLine.vue"
import StatusItems from "@/ext/StatusItems.vue"
import { useSessionWaits } from "@/components/session-v2/model/useSessionWaits"
import { tabKeyFor } from "@/components/session-v2/model/creatureKeys"
import { useV2T } from "@/components/session-v2/model/v2Strings"

/** The desktop session bar (chrome): status and name, the session tabs fused into the page below, who waits for the user while the chat is not shown, the status items of extensions, stop. While its machine is away the session cannot be stopped. */
defineEmits(["stop"])

const ctx = useSessionV2()
const sessionTitle = useSessionTitle({ target: () => ctx.instanceId.value })
const t = useV2T()
const { asks } = useSessionWaits(ctx)

function answer(ask) {
  ctx.setTab("chat")
  ctx.chat.openTab(ask.tab || tabKeyFor(ask.who, ctx.chat._rootSourceName))
}
const STATUSES = new Set(["running", "away"])
const status = computed(() => ctx.instance.value?.status)
const away = computed(() => status.value === "away")
const state = computed(() => (asks.value.length ? "waiting" : creatureState(STATUSES.has(status.value) ? status.value : "stopped", isSessionBusy(ctx.chat))))
const name = computed(() => {
  const inst = ctx.instance.value
  return sessionTitle.label.value || inst?.config_name || inst?.creatures?.[0]?.name || ctx.instanceId.value
})
</script>
