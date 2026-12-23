<template>
  <div class="kt-v2 kt-v2-canvas h-full flex flex-col overflow-hidden" data-test="session-v2">
    <TouchHeader v-show="!(room.keyboard.value && room.sideways.value && columns === 1)" :root="alone" :pill-except="(item) => item.key === askingKey" test-id="touch-session-header" @back="back">
      <template #title>
        <button type="button" class="flex-1 min-w-0 h-12 flex flex-col justify-center text-left rounded-lg active:bg-warm-200/60 dark:active:bg-warm-800" :class="alone ? 'px-3' : 'px-1.5'" :aria-label="`${name}. ${line}. ${t('touch.session.inside')}`" data-test="touch-session-title" @click="ctx.openSheet('inside')">
          <span class="flex items-center gap-1 min-w-0 text-base leading-5 font-semibold text-warm-800 dark:text-warm-100"
            ><span class="truncate" data-test="touch-title">{{ name }}</span
            ><span class="i-carbon-chevron-down text-xs text-warm-400 shrink-0"
          /></span>
          <span class="flex items-center gap-1.5 min-w-0 text-[12.5px] leading-4 text-warm-600 dark:text-warm-400"
            ><span v-if="waiters.length" class="i-carbon-warning-alt text-amber shrink-0" /><CreatureMark v-else :state="state" data-test="touch-session-mark" /><span class="truncate" data-test="touch-session-state">{{ line }}</span></span
          >
        </button>
      </template>
      <template v-if="room.sideways.value" #actions><StripBar top :waiting="waiters" /></template>
    </TouchHeader>
    <MachineNotice v-if="machine && !room.keyboard.value" strip :machine="machine" :session-name="sessionName" />
    <div class="flex-1 min-h-0 relative overflow-hidden">
      <ChatTab class="absolute inset-0">
        <template #above="{ atEnd, find }">
          <ApprovalDock v-model:asking="askingKey" class="kt-v2-canvas" :asks="asks" :tight="room.tight.value" :at-end="atEnd" @find="find" />
          <StripBar v-if="room.strip.value" :waiting="waiters" />
        </template>
      </ChatTab>
    </div>
    <div v-if="!room.keyboard.value" class="kt-v2-chrome shrink-0 h-[env(safe-area-inset-bottom)]" />
    <TouchLayers @stop="$emit('stop')" />
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import MachineNotice from "@/components/cluster/away/MachineNotice.vue"
import CreatureMark from "@/components/common/CreatureMark.vue"
import ChatTab from "@/components/session-v2/chat/ChatTab.vue"
import { conversationRows } from "@/components/session-v2/model/phone/phoneModel"
import { useSessionV2 } from "@/components/session-v2/model/sessionContext"
import { rosterPending } from "@/components/session-v2/model/sessionModel"
import { useSessionDrives } from "@/components/session-v2/model/useSessionDrives"
import { useSessionWaits } from "@/components/session-v2/model/useSessionWaits"
import StripBar from "@/components/session-v2/touch/StripBar.vue"
import TouchLayers from "@/components/session-v2/touch/TouchLayers.vue"
import ApprovalDock from "@/components/session-v2/touch/ask/ApprovalDock.vue"
import { waitersOf } from "@/components/session-v2/touch/model/asks"
import { sessionState, stateLine } from "@/components/session-v2/touch/model/inside"
import { useSessionRoom } from "@/components/session-v2/touch/useSessionRoom"
import TouchHeader from "@/components/shell/touch/TouchHeader.vue"
import { waitLine } from "@/components/shell/touch/waiting/approval"
import { useSessionTitle } from "@/composables/useSessionTitle"
import { useShellKind } from "@/composables/useShellKind"
import { useTouchBack } from "@/nav/useTouchBack"
import { useI18n } from "@/utils/i18n"

/**
 * A session on a phone: its name and state on top, the chat, and over the
 * composer the strip of its creatures and channels with the question that
 * waits. The name and the jar open all that is inside the session; everything
 * opened from there lies over the chat, which stays as it is.
 */
defineProps({ machine: { type: Object, default: null }, sessionName: { type: String, default: "" } })
defineEmits(["stop"])

const ctx = useSessionV2()
const { t } = useI18n()
const room = useSessionRoom()
const { back, alone } = useTouchBack()
const { columns } = useShellKind()
const title = useSessionTitle({ target: () => ctx.instanceId.value })
useSessionDrives(ctx, { poll: true })

const askingKey = ref("")
const { asks } = useSessionWaits(ctx)
const waiters = computed(() => waitersOf(asks.value))
const rows = computed(() => conversationRows(ctx.instance.value, ctx.chat))
const away = computed(() => ctx.instance.value?.status === "away")
const state = computed(() => (away.value ? "away" : sessionState(rows.value)))
const name = computed(() => title.label.value || ctx.instance.value?.config_name || ctx.instance.value?.creatures?.[0]?.name || ctx.instanceId.value)
const line = computed(() => (asks.value.length ? waitLine(asks.value[0], name.value, t) : away.value ? t("machine.awayShort") : rosterPending(ctx.instance.value) ? t("touch.session.loading") : t(...stateLine(rows.value))))
</script>
