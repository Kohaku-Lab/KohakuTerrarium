<template>
  <AppSheet :title="picked || `# ${channel}`" :close-label="t('close')" test-id="room-members-sheet" :depth="picked ? 2 : ctx.sheetDepth.value" @close="ctx.closeSheet()" @back="back">
    <template v-if="picked">
      <button v-for="action in actions" :key="action.id" type="button" class="kt-v2-line w-full min-h-[50px] flex items-center gap-3 px-4 border-0 bg-transparent text-left kt-text-emphasis active:bg-warm-200/60 dark:active:bg-warm-800" :class="[action.danger ? 'text-coral-shadow dark:text-coral-light' : 'text-warm-800 dark:text-warm-100', action.line ? '!border-t' : '']" :data-test="`member-act-${action.id}`" @click="run(action)">
        <span class="flex-1 min-w-0 truncate">{{ action.label }}</span
        ><span v-if="action.on" class="i-carbon-checkmark kt-text-title text-iolite dark:text-iolite-light" />
      </button>
    </template>
    <template v-else>
      <p v-if="people.about.value" class="px-4 pt-3 kt-text-body leading-normal text-warm-600 dark:text-warm-400">{{ people.about.value }}</p>
      <RoomFinder :session="ctx.sessionId.value" :channel="channel" touch @go="goTo">
        <MemberList :channel="channel" :people="people" touch @options="(name) => (picked = name)" @opened="ctx.closeSheet()" />
      </RoomFinder>
    </template>
  </AppSheet>
</template>

<script setup>
import { computed, ref } from "vue"

import AppSheet from "@/design/sheet/AppSheet.vue"
import RoomFinder from "@/features/session/room/find/RoomFinder.vue"
import MemberList from "@/features/session/room/members/MemberList.vue"
import { memberActions } from "@/features/session/room/members/memberActions"
import { useRoomMembers } from "@/features/chat/room/useRoomMembers"
import { tabKeyFor } from "@/state/sessions/members/creatureKeys"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { useI18n } from "@/platform/i18n/i18n"

/** A channel on a phone: a field to find messages, what was decided, who is in it, and for one member what it does here. */
const props = defineProps({ channel: { type: String, required: true } })

const ctx = useSessionV2()
const t = useV2T()
const { t: it } = useI18n()
const people = useRoomMembers(ctx, () => props.channel)
const picked = ref("")

const actions = computed(() =>
  picked.value
    ? memberActions({
        people,
        name: picked.value,
        t,
        say: it,
        chat: ctx.chat,
        open: () => {
          ctx.chat.openTab(tabKeyFor(picked.value, ctx.chat._rootSourceName))
          ctx.closeSheet()
        },
      })
    : [],
)
function goTo(message) {
  ctx.closeSheet()
  ctx.chat.landing = { tab: `ch:${props.channel}`, message }
}
function run(action) {
  action.run()
  picked.value = ""
}
function back() {
  if (picked.value) picked.value = ""
  else ctx.backSheet()
}
</script>
