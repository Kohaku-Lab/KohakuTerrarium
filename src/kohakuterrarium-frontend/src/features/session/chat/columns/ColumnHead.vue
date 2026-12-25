<template>
  <header class="kt-v2-panel kt-v2-line h-9 shrink-0 flex items-center gap-2 pl-4 pr-2 border-b kt-text-body font-medium text-warm-700 dark:text-warm-200" data-test="v2-column-head">
    <span v-if="option?.kind === 'channel'" class="text-aquamarine-shadow dark:text-aquamarine-light">#</span>
    <CreatureMark v-else-if="option" :state="creatureState(option.status, creatureWork(ctx.chat, tabKey))" />
    <LookButton v-if="option?.creature" :look="option.creature.look" :size="22" :changes="ctx.canChangeLook(option.creature)" @change="ctx.changeLook(option.creature)" />
    <span class="truncate">{{ option?.name || "" }}</span>
    <SiteChip v-if="otherMachine(option?.creature)" :node-id="otherMachine(option.creature)" always-show data-test="v2-column-machine" />
    <span class="flex-1" />
    <button v-if="option?.kind === 'channel' && membersShown !== null" type="button" class="h-7 px-2 rounded-md flex items-center gap-1.5 hover:bg-warm-200/60 dark:hover:bg-warm-800" :class="membersShown ? 'text-iolite dark:text-iolite-light' : 'text-warm-500'" :aria-pressed="membersShown" :title="t('members.show')" data-test="v2-column-members" @click="$emit('members')"><span class="i-carbon-user-multiple" />{{ memberCount }}</button>
    <button v-if="closable" type="button" class="w-7 h-7 rounded-md flex items-center justify-center text-warm-400 hover:text-warm-700 dark:hover:text-warm-200 hover:bg-warm-200/60 dark:hover:bg-warm-800" :title="t('rail.closeBeside')" :aria-label="t('rail.closeBeside')" data-test="v2-second-close" @click="$emit('close')"><span class="i-carbon-close" /></button>
  </header>
</template>

<script setup>
import { computed } from "vue"

import CreatureMark from "@/design/marks/CreatureMark.vue"
import SiteChip from "@/features/cluster/SiteChip.vue"
import LookButton from "@/features/looks/choose/LookButton.vue"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { channelMembers, conversationOptions, creatureState, creatureWork, otherMachine } from "@/state/sessions/members/creatures"
import { useV2T } from "@/platform/i18n/sessionTexts"

/** Names the conversation of one column while two are shown. */
const props = defineProps({
  tabKey: { type: String, default: null },
  closable: { type: Boolean, default: false },
  // Whether the members of a channel are open; null leaves the button out.
  membersShown: { type: Boolean, default: null },
})
defineEmits(["close", "members"])

const ctx = useSessionV2()
const t = useV2T()
const option = computed(() => conversationOptions(ctx.instance.value, ctx.chat._rootSourceName).find((o) => o.key === props.tabKey))
const memberCount = computed(() => (option.value?.kind === "channel" ? channelMembers(ctx.instance.value, option.value.name).length : 0))
</script>
