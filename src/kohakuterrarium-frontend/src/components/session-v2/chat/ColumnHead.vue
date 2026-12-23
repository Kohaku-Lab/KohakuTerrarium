<template>
  <header class="kt-v2-panel kt-v2-line h-9 shrink-0 flex items-center gap-2 pl-4 pr-2 border-b text-xs font-medium text-warm-700 dark:text-warm-200" data-test="v2-column-head">
    <span v-if="option?.kind === 'channel'" class="text-aquamarine">#</span>
    <CreatureMark v-else-if="option" :state="creatureState(option.status, isCreatureBusy(ctx.chat, tabKey))" />
    <span class="truncate flex-1">{{ option?.name || "" }}</span>
    <button v-if="closable" type="button" class="w-7 h-7 rounded-md flex items-center justify-center text-warm-400 hover:text-warm-700 dark:hover:text-warm-200 hover:bg-warm-100 dark:hover:bg-warm-800" :title="t('rail.closeBeside')" :aria-label="t('rail.closeBeside')" data-test="v2-second-close" @click="$emit('close')"><span class="i-carbon-close" /></button>
  </header>
</template>

<script setup>
import { computed } from "vue"

import CreatureMark from "@/components/common/CreatureMark.vue"
import { useSessionV2 } from "@/components/session-v2/model/sessionContext"
import { conversationOptions, creatureState, isCreatureBusy } from "@/components/session-v2/model/sessionModel"
import { useV2T } from "@/components/session-v2/model/v2Strings"

/** Names the conversation of one column while two are shown. */
const props = defineProps({
  tabKey: { type: String, default: null },
  closable: { type: Boolean, default: false },
})
defineEmits(["close"])

const ctx = useSessionV2()
const t = useV2T()
const option = computed(() => conversationOptions(ctx.instance.value, ctx.chat._rootSourceName).find((o) => o.key === props.tabKey))
</script>
