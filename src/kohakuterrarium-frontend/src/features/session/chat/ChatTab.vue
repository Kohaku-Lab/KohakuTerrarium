<template>
  <div ref="rootEl" class="h-full min-h-0 flex overflow-hidden">
    <ConversationRail v-if="showRail" ref="railRef" :beside="second.shown.value" :can-open-beside="second.offered.value" @open-beside="second.open" @close-beside="second.close" />
    <div ref="columnsEl" class="flex-1 min-w-0 min-h-0 flex" data-test="v2-columns">
      <section class="flex-1 min-w-0 min-h-0 flex flex-col" @pointerdown.capture="ctx.secondFocused.value = false" @focusin="ctx.secondFocused.value = false">
        <ColumnHead v-if="second.shown.value" :tab-key="ctx.chat.activeTab" :members-shown="second.roomForMembers.value ? null : membersOver" @members="membersOver = !membersOver" />
        <div ref="columnHostEl" class="flex-1 min-h-0 relative" :style="[dockClearance, dockFloor]" data-test="v2-chat-column-host">
          <ChatColumn ref="columnRef" :reserve-right="reserveForWidget" :strip="false">
            <template v-if="$slots.above" #above="scope"><slot name="above" v-bind="scope" /></template>
          </ChatColumn>
          <button v-if="activeChannel && !isCompact && !membersOpen && second.roomForMembers.value" class="kt-v2-float kt-v2-edge absolute top-3 right-4 z-20 h-8 px-2.5 rounded-lg border shadow-sm flex items-center gap-1.5 text-xs text-warm-600 dark:text-warm-300 hover:text-iolite" :title="t('members.show')" data-test="channel-members-show" @click="setMembersOpen(true)"><span class="i-carbon-user-multiple" />{{ t("room.members", { n: memberCount }) }}</button>
          <MembersPanel v-if="activeChannel && second.shown.value && !second.roomForMembers.value && membersOver" class="absolute inset-y-0 right-0 z-20 shadow-lg" :channel="activeChannel" @hide="membersOver = false" />
          <div v-if="!isCompact" class="kt-v2-dock-stack absolute right-4 z-30 flex flex-col items-end gap-2 pointer-events-none" data-test="v2-dock-stack">
            <div v-if="ctx.widget.value" class="pointer-events-auto"><WidgetFrame :id="ctx.widget.value" :key="ctx.widget.value" /></div>
            <div ref="dockEl" class="pointer-events-auto" data-test="v2-dock-slot"><Dock /></div>
          </div>
        </div>
      </section>
      <div v-if="second.shown.value" class="flex-1 min-w-0 min-h-0 flex"><SecondColumn @close="second.close" /></div>
    </div>
    <template v-if="!isCompact">
      <MembersPanel v-if="activeChannel && membersOpen && second.roomForMembers.value" :channel="activeChannel" @hide="setMembersOpen(false)" />
      <SideView v-if="ctx.side.value" :side="ctx.side.value" />
      <AddDialog v-if="ctx.addKind.value" :key="ctx.addKind.value" :kind="ctx.addKind.value" :channel="ctx.addChannel?.value" />
    </template>
  </div>
</template>

<script setup>
import { computed, provide, ref } from "vue"

import { WIDGET_SURFACE_KEY } from "@/features/chat/widgets/useWidget"
import MembersPanel from "@/features/room/members/MembersPanel.vue"
import AddDialog from "@/features/session/add/AddDialog.vue"
import ChatColumn from "@/features/session/chat/ChatColumn.vue"
import ColumnHead from "@/features/session/chat/ColumnHead.vue"
import ConversationRail from "@/features/session/chat/ConversationRail.vue"
import { useBottomFootprint } from "@/features/session/chat/useBottomFootprint"
import { useSecondColumn } from "@/features/session/chat/useSecondColumn"
import Dock from "@/features/session/dock/Dock.vue"
import WidgetFrame from "@/features/session/dock/WidgetFrame.vue"
import { useSessionCanvas } from "@/features/session/model/canvas/sessionCanvas"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { channelMembers } from "@/features/session/model/sessionModel"
import { useV2T } from "@/features/session/model/v2Strings"
import SideView from "@/features/session/side/SideView.vue"
import { useDensity } from "@/platform/device/useDensity"
import { provideCodePin } from "@/features/chat/markdown/codePin"
import { lazyView } from "@/platform/pageVersion/lazyView"
import { readLocalPref, writeLocalPref } from "@/platform/prefs/uiPrefs"

const SecondColumn = lazyView(() => import("@/features/session/chat/SecondColumn.vue"), { prefetch: false })

/**
 * The Chat tab: the conversation rail (agents and channels) on the left,
 * the chat column, the open channel's member list (shown by default,
 * hideable), the dock with its floating widget at the column's
 * bottom-right, the side view when one is open, and the "Add to session"
 * dialog. A second conversation picked in the rail stands beside the first
 * where both fit (see `useSecondColumn`). Phones get only the chat column,
 * with the `above` slot over its composer.
 */
const MEMBERS_KEY = "kt.v2.members.open"
const ctx = useSessionV2()
const t = useV2T()
const canvas = useSessionCanvas()
const { isExpansive, isCompact } = useDensity()
const activeChannel = computed(() => {
  const tab = ctx.chat.activeTab || ""
  return tab.startsWith("ch:") ? tab.slice(3) : ""
})
const membersOpen = ref(readLocalPref(MEMBERS_KEY) !== "0")
const memberCount = computed(() => channelMembers(ctx.instance.value, activeChannel.value).length)
// Beside a second conversation the list may have no room of its own and then lies over the column.
const membersOver = ref(false)

// Chat stubs reveal side-panel widgets in the side view and canvas widgets in the canvas.
provide(WIDGET_SURFACE_KEY, {
  surfaces: ["side-panel", "canvas"],
  open(surface, widgetId) {
    if (surface === "side-panel") ctx.openSide("widgets", { eventId: widgetId })
    if (surface === "canvas") canvas.showWidget(widgetId)
  },
})
provideCodePin((block) => canvas.locals.pinBlock(block))
function setMembersOpen(value) {
  membersOpen.value = value
  writeLocalPref(MEMBERS_KEY, value ? "1" : "0")
}
const showRail = computed(() => !isCompact.value)
const rootEl = ref(null)
const railRef = ref(null)
const columnsEl = ref(null)
const second = useSecondColumn(ctx, { root: rootEl, rail: railRef, columns: columnsEl }, { phone: isCompact })
// On wide screens an open widget takes its own lane, so it never covers the composer; beside a side view or a second conversation the column is too narrow for a lane.
const reserveForWidget = computed(() => !!ctx.widget.value && isExpansive.value && !ctx.side.value && !second.shown.value)
// The dock floats over the column's bottom-right; the transcript pads its tail past it.
const columnHostEl = ref(null)
const dockEl = ref(null)
// The dock rests on the composer where it would cover it, so queued messages, a long draft or
// attachments push it up instead of sliding under it. An open widget keeps the stack in place (in its
// lane, or floating where a lift would push it off the top), and an empty chat centres the composer.
const columnRef = ref(null)
const composerColumnEl = computed(() => {
  const column = columnRef.value
  return column && !column.empty && !ctx.widget.value ? column.composerColumnEl : null
})
const dockFloor = useBottomFootprint(columnHostEl, composerColumnEl, "--kt-v2-dock-floor", { beside: dockEl })
const dockClearance = useBottomFootprint(columnHostEl, dockEl, "--kt-dock-clearance", { moved: dockFloor })
</script>

<style scoped>
/* 6rem above the column bottom, or 0.5rem above a composer it would cover, but never so high that
   the dock's More menu (it opens upward, about 17.5rem with the pill) would leave the column. */
.kt-v2-dock-stack {
  bottom: clamp(6rem, var(--kt-v2-dock-floor, 0px) + 0.5rem, 100% - 18rem);
}
</style>
