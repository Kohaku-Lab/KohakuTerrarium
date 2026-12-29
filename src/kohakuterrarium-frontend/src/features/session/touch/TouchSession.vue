<template>
  <div class="kt-v2 kt-v2-canvas h-full flex flex-col overflow-hidden" data-test="session-v2">
    <TouchHeader v-if="!ctx.sole.value" :class="{ 'kt-phone-room': channel }" v-show="!room.low.value && !(room.keyboard.value && room.sideways.value && (columns === 1 || cramped))" :root="alone" :pill-except="isHere" test-id="touch-session-header" @back="back">
      <template #title>
        <button type="button" class="flex-1 min-w-0 h-12 [@media(hover:hover)_and_(pointer:fine)]:flex-initial [@media(hover:hover)_and_(pointer:fine)]:mr-auto [@media(hover:hover)_and_(pointer:fine)]:h-10 flex flex-col justify-center text-left rounded-lg active:bg-warm-200/60 dark:active:bg-warm-800" :class="alone ? 'px-3' : 'px-1.5'" :aria-label="`${name}. ${line}. ${t('touch.session.inside')}`" data-test="touch-session-title" :data-control="room.sideways.value || columns === 2 ? null : 'session.inside'" @click="ctx.openSheet('inside')">
          <span class="flex items-center gap-1 min-w-0 text-base leading-5 font-semibold text-warm-800 dark:text-warm-100"
            ><span class="truncate" data-test="touch-title">{{ name }}</span
            ><span class="i-carbon-chevron-down text-xs text-warm-400 shrink-0"
          /></span>
          <span class="flex items-center gap-1.5 min-w-0 text-[12.5px] leading-4 text-warm-600 dark:text-warm-400"
            ><CreatureMark v-if="!about" :state="mark" data-test="touch-session-mark" /><span class="truncate" data-test="touch-session-state"><span v-if="about" class="font-semibold text-aquamarine-shadow dark:text-aquamarine-light"># </span>{{ line }}</span></span
          >
        </button>
      </template>
      <template v-if="room.sideways.value || channel" #actions>
        <StripBar v-if="room.sideways.value" top :waiting="waiters" :asked="asked" />
        <button v-if="channel" type="button" class="shrink-0 min-w-11 h-11 px-2.5 flex items-center justify-center gap-1.5 rounded-full text-[14px] font-mono text-warm-600 dark:text-warm-400 active:bg-warm-200/60 dark:active:bg-warm-800" :aria-label="v2t('room.members', { n: members })" data-test="touch-room-members" @click="ctx.openSheet('members', { channel })"><span class="i-carbon-user-multiple text-lg" />{{ members }}</button>
      </template>
    </TouchHeader>
    <MachineNotice v-if="machine" v-show="!room.keyboard.value" strip :machine="machine" :session-name="sessionName" />
    <!-- Over what was opened on top of the chat, it lies at the foot of the screen. -->
    <Teleport v-if="view" to="body" :disabled="!ctx.layers.value.length"><ViewChangeLine v-show="!room.keyboard.value" :view="view" :floating="ctx.layers.value.length > 0" /></Teleport>
    <SplitNotice v-show="!room.keyboard.value" />
    <StandingNotes v-show="!room.keyboard.value" />
    <ConfigNotes v-show="!room.keyboard.value" />
    <div class="flex-1 min-h-0 relative overflow-hidden" :class="{ 'kt-phone-room': channel }">
      <ChatTab class="absolute inset-0">
        <template #above="{ atEnd, find }">
          <ApprovalDock v-model:asking="askingKey" class="kt-v2-canvas" :asks="asks" :tight="room.tight.value" :at-end="atEnd" @find="find" />
          <StripBar v-if="room.strip.value && columns === 2 && !ctx.sole.value" :waiting="waiters" :asked="asked" />
        </template>
      </ChatTab>
    </div>
    <div v-if="!room.keyboard.value" class="kt-v2-chrome shrink-0 h-[env(safe-area-inset-bottom)]" />
    <TouchLayers @stop="$emit('stop')" />
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import { channelOf } from "@/features/chat/room/rows"
import ViewChangeLine from "@/features/chat/widgets/view/ViewChangeLine.vue"
import MachineNotice from "@/features/cluster/away/MachineNotice.vue"
import CreatureMark from "@/design/marks/CreatureMark.vue"
import ChatTab from "@/features/session/chat/columns/ChatTab.vue"
import { conversationRows } from "@/features/session/model/phone/phoneModel"
import { useLesson } from "@/features/pointing/lessons/useLesson"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { besideSoleName, channelMembers, creatureOfTab, isSessionBusy, whereabouts, rosterPending } from "@/state/sessions/members/creatures"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { useSessionDrives } from "@/features/session/model/useSessionDrives"
import { useSessionWaits } from "@/features/session/model/useSessionWaits"
import ConfigNotes from "@/features/session/ConfigNotes.vue"
import SplitNotice from "@/features/session/SplitNotice.vue"
import StandingNotes from "@/features/session/StandingNotes.vue"
import StripBar from "@/features/session/touch/StripBar.vue"
import TouchLayers from "@/features/session/touch/TouchLayers.vue"
import ApprovalDock from "@/features/session/touch/ask/ApprovalDock.vue"
import { isAsking, markOf, waitersOf } from "@/state/waiting/asks"
import { sessionState, stateLine } from "@/features/session/touch/model/inside"
import { useSessionRoom } from "@/features/session/touch/useSessionRoom"
import TouchHeader from "@/features/phone/TouchHeader.vue"
import { waitLine } from "@/state/waiting/approval"
import { useSessionTitle } from "@/state/sessions/names/useSessionTitle"
import { useShellKind } from "@/platform/device/useShellKind"
import { useCramped } from "@/features/phone/useCramped"
import { useTouchBack } from "@/features/phone/useTouchBack"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * A session on a phone: its name and state on top, the chat, and over the
 * composer the strip of its creatures and channels with the question that
 * waits. In a channel the header names it and opens its members. The name and the jar open all that is inside the session; everything
 * opened from there lies over the chat, which stays as it is. A page about one creature
 * (`ctx.sole`) draws its own header.
 */
defineProps({
  machine: { type: Object, default: null },
  sessionName: { type: String, default: "" },
  // The page as a view a creature may change (`model/sessionView.js`).
  view: { type: Object, default: null },
})
defineEmits(["stop"])

const ctx = useSessionV2()
const { t } = useI18n()
const v2t = useV2T()
const room = useSessionRoom()
useLesson("channels", { busy: () => isSessionBusy(ctx.chat) })
const { back, alone } = useTouchBack()
const { columns } = useShellKind()
const cramped = useCramped()
const title = useSessionTitle({ target: () => ctx.instanceId.value, given: () => [ctx.instance.value?.config_name] })
useSessionDrives(ctx, { poll: true })

const askingKey = ref("")
const { asks, left } = useSessionWaits(ctx)
/** What is asked in the open conversation stands in it or over the composer. */
const isHere = (item) => item.key === askingKey.value || (item.sessionId === (ctx.chat._instanceGraphId || ctx.instanceId.value) && item.tab === ctx.chat.activeTab)
const waiters = computed(() => waitersOf(asks.value))
const asked = computed(() => waitersOf(left.value))
const rows = computed(() => conversationRows(ctx.instance.value, ctx.chat))
const away = computed(() => ctx.instance.value?.status === "away")
const state = computed(() => (away.value ? "away" : sessionState(rows.value)))
const mark = computed(() => markOf(state.value, { waits: waiters.value.length > 0, asked: asked.value.length > 0 }))
const name = title.name
// The open channel, named under the session while nothing waits for the user.
const channel = computed(() => channelOf(ctx.chat.activeTab))
const members = computed(() => channelMembers(ctx.instance.value, channel.value).length)
const about = computed(() => {
  if (!channel.value || asks.value.length || away.value) return ""
  const { description } = (ctx.instance.value?.channels || []).find((c) => c.name === channel.value) || {}
  return [channel.value, description].filter(Boolean).join(" · ")
})
// What the open conversation of a team is on, when that is another machine.
const machineOpen = computed(() => ((ctx.instance.value?.creatures || []).length > 1 ? whereabouts(creatureOfTab(ctx.instance.value, ctx.chat.activeTab, ctx.chat._rootSourceName)) : ""))
// Of a team, whose conversation is open: on a phone nothing else says it.
const openName = computed(() => (columns.value === 1 && !room.sideways.value && (ctx.instance.value?.creatures || []).length > 1 && creatureOfTab(ctx.instance.value, ctx.chat.activeTab, ctx.chat._rootSourceName)?.name) || "")
const line = computed(() => about.value || (isAsking(mark.value) ? waitLine([...asks.value, ...left.value][0], name.value, t) : away.value ? t("machine.awayShort") : rosterPending(ctx.instance.value) ? t("touch.session.loading") : [besideSoleName(ctx.instance.value, name.value), openName.value, machineOpen.value, ...stateLine(rows.value).map((part) => t(...part))].filter(Boolean).join(" · ")))
</script>
