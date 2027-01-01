<template>
  <div ref="rootEl" class="h-full min-h-0 flex overflow-hidden supports-[overflow:clip]:overflow-clip">
    <div ref="areaEl" class="relative flex-1 min-w-0 min-h-0 flex" :style="{ '--chat-text': textSize('chat') }" data-test="v2-chat-area">
      <ConversationRail v-if="showRail" ref="railRef" :beside="second.shown.value" :can-open-beside="second.offered.value" @open-beside="second.open" @close-beside="second.close" />
      <div ref="columnsEl" class="flex-1 min-w-0 min-h-0 flex" data-test="v2-columns">
        <section class="flex-1 min-w-0 min-h-0 flex flex-col" data-region @pointerdown.capture="ctx.secondFocused.value = false" @focusin="ctx.secondFocused.value = false">
          <ColumnHead v-if="second.shown.value" :tab-key="ctx.chat.activeTab" :members-shown="second.roomForMembers.value || pinnedWindow ? null : membersOver" @members="membersOver = !membersOver" />
          <div v-if="membersHidden" class="shrink-0 flex justify-end px-4 pt-3 pb-1">
            <button class="kt-v2-float kt-v2-edge h-8 px-2.5 rounded-lg border flex items-center gap-1.5 kt-text-body text-warm-600 dark:text-warm-300 hover:text-iolite" :title="t('members.show')" data-test="channel-members-show" @click="showMembers"><span class="i-carbon-user-multiple" />{{ t("room.members", { n: memberCount }) }}</button>
          </div>
          <div ref="columnHostEl" class="flex-1 min-h-0 relative" :class="{ 'kt-v2-dock-row': dockRow }" :style="place.column.value" data-test="v2-chat-column-host">
            <ChatColumn ref="columnRef" :strip="false" :tab="soleTab" :place="!ctx.sole.value" :room-below="place.under.value" @sent="rest.take">
              <template v-if="$slots.above" #above="scope"><slot name="above" v-bind="scope" /></template>
            </ChatColumn>
            <MembersPanel v-if="activeChannel && !isCompact && !pinnedWindow && !second.roomForMembers.value && membersOver" class="absolute top-0 bottom-[var(--kt-v2-dock-floor,0px)] right-0 z-20 !h-auto border-b shadow-lg" :style="dockFloor" :channel="activeChannel" @hide="membersOver = false" />
          </div>
        </section>
        <SecondColumn v-if="second.shown.value" @close="second.close" />
      </div>
      <MembersPanel v-if="membersBeside" class="relative" :channel="activeChannel" @hide="setMembersOpen(false)" />
      <div v-if="!isCompact" class="kt-v2-dock-stack absolute z-30 flex flex-col items-end justify-end pointer-events-none" :style="[dockFloor, place.dock.value]" data-test="v2-dock-stack">
        <Transition name="kt-v2-window"
          ><div v-if="ctx.widget.value" ref="windowEl" class="kt-v2-window min-h-0 flex flex-col pointer-events-auto"><WidgetFrame :id="ctx.widget.value" :key="ctx.widget.value" /></div
        ></Transition>
        <div ref="dockEl" class="shrink-0 pointer-events-auto" data-test="v2-dock-slot"><Dock v-if="!ctx.sole.value" /></div>
      </div>
    </div>
    <template v-if="!isCompact">
      <SideView v-if="ctx.side.value" ref="sideRef" :side="ctx.side.value" :channel="activeChannel" />
      <AddDialog v-if="ctx.addKind.value" :key="ctx.addKind.value" :kind="ctx.addKind.value" :channel="ctx.addChannel?.value" />
    </template>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, provide, ref, watch, watchEffect } from "vue"

import { WIDGET_SURFACE_KEY } from "@/features/chat/widgets/useWidget"
import MembersPanel from "@/features/session/room/members/MembersPanel.vue"
import AddDialog from "@/features/session/add/AddDialog.vue"
import ChatColumn from "@/features/session/chat/ChatColumn.vue"
import ColumnHead from "@/features/session/chat/columns/ColumnHead.vue"
import ConversationRail from "@/features/session/chat/columns/ConversationRail.vue"
import { useDockRest } from "@/features/session/chat/columns/useDockRest"
import { useFloatingWindowBack } from "@/features/session/chat/columns/useFloatingWindowBack"
import { useSecondColumn } from "@/features/session/chat/columns/useSecondColumn"
import { useWindowPlace } from "@/features/session/chat/columns/useWindowPlace"
import { textSize } from "@/platform/textSize/sizes"
import Dock from "@/features/session/dock/Dock.vue"
import WidgetFrame from "@/features/session/dock/WidgetFrame.vue"
import { useSessionCanvas } from "@/features/session/model/canvas/sessionCanvas"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { channelMembers } from "@/state/sessions/members/creatures"
import { useV2T } from "@/platform/i18n/sessionTexts"
import SideView from "@/features/session/side/SideView.vue"
import { useDensity } from "@/platform/device/useDensity"
import { lazyView } from "@/platform/pageVersion/lazyView"
import { getHybridPrefSync, setHybridPref } from "@/platform/prefs/uiPrefs"

const SecondColumn = lazyView(() => import("@/features/session/chat/columns/SecondColumn.vue"), { prefetch: false })

/**
 * The Chat tab: the conversation rail (agents and channels) on the left,
 * the chat column, the open channel's member list (shown by default,
 * hideable), the dock at the bottom right of the columns with its window, which lies over the
 * list and the column (see `useWindowPlace`), the side view when one is open,
 * and the "Add to session" dialog. A second conversation picked in the rail stands beside the first
 * where both fit (see `useSecondColumn`). Phones get only the chat column,
 * with the `above` slot over its composer. Where the page is about one creature (`ctx.sole`)
 * there is only the column with its conversation, and what it opens beside itself.
 */
const MEMBERS_KEY = "kt.v2.members.open"
const ctx = useSessionV2()
const t = useV2T()
const canvas = useSessionCanvas()
const { isCompact } = useDensity()
useFloatingWindowBack(ctx)
// Before the chat knows its session, nothing can be written to it.
const soleTab = computed(() => (ctx.chat._instanceId ? ctx.sole.value : ""))
let release = null
watch(
  ctx.sole,
  (key) => {
    release?.()
    release = key ? ctx.chat.showTab(key) : null
  },
  { immediate: true },
)
onBeforeUnmount(() => release?.())
const activeChannel = computed(() => {
  const tab = ctx.sole.value || ctx.chat.activeTab || ""
  return tab.startsWith("ch:") ? tab.slice(3) : ""
})
const membersOpen = ref(getHybridPrefSync(MEMBERS_KEY) !== "0")
const memberCount = computed(() => channelMembers(ctx.instance.value, activeChannel.value).length)
// Beside a second conversation or a side view the list may have no room of its own and then lies over the column.
const membersOver = ref(false)

// Chat stubs reveal side-panel widgets in the side view and canvas widgets in the canvas.
provide(WIDGET_SURFACE_KEY, {
  surfaces: ["side-panel", "canvas"],
  open(surface, widgetId) {
    if (surface === "side-panel") ctx.openSide("widgets", { eventId: widgetId })
    if (surface === "canvas") canvas.showWidget(widgetId)
  },
})
function setMembersOpen(value) {
  membersOpen.value = value
  setHybridPref(MEMBERS_KEY, value ? "1" : "0")
}
const showRail = computed(() => !isCompact.value && !ctx.sole.value)
const rootEl = ref(null)
const railRef = ref(null)
const columnsEl = ref(null)
const sideRef = ref(null)
const second = useSecondColumn(ctx, { root: rootEl, rail: railRef, columns: columnsEl, side: sideRef }, { phone: isCompact })
// A pinned window has the members in its own place.
const pinnedWindow = computed(() => ctx.side.value?.kind === "widget")
const membersBeside = computed(() => !isCompact.value && !pinnedWindow.value && !!activeChannel.value && membersOpen.value && second.roomForMembers.value)
const membersHidden = computed(() => !isCompact.value && !pinnedWindow.value && !!activeChannel.value && (second.roomForMembers.value ? !membersOpen.value : !membersOver.value && !second.shown.value))
function showMembers() {
  if (second.roomForMembers.value) setMembersOpen(true)
  else membersOver.value = true
}
watch(second.roomForMembers, () => (membersOver.value = false))
const areaEl = ref(null)
const columnHostEl = ref(null)
const dockEl = ref(null)
// The dock stands in the margin beside the reading column. Where there is no margin it rests on the
// composer, in a row the column keeps free of messages (`useDockRest`); an empty chat centres the composer.
const columnRef = ref(null)
const windowEl = ref(null)
const columnEmpty = computed(() => !!columnRef.value?.empty)
const composerEl = computed(() => columnRef.value?.composerColumnEl || null)
// The dock moves sideways without a new size when a second conversation opens.
const dockRight = ref("")
const rest = useDockRest({ area: areaEl, column: columnHostEl, composer: computed(() => (columnEmpty.value ? null : composerEl.value)), dock: dockEl }, { moved: dockRight, opens: () => !ctx.chat._historyLoaded })
const { style: dockFloor, row: dockRow } = rest
watch(() => ctx.chat.activeTab, rest.settle, { flush: "post" })
const place = useWindowPlace(
  { area: areaEl, first: columnHostEl, columns: columnsEl, composer: composerEl, window: windowEl },
  {
    open: computed(() => !!ctx.widget.value && !isCompact.value),
    second: computed(() => !!second.shown.value),
    empty: columnEmpty,
    floor: rest.floor,
    row: dockRow,
    size: computed(() => textSize("chat")),
  },
)
watchEffect(() => (dockRight.value = place.dock.value.right))
</script>

<style scoped>
/* The dock stands 6rem above the bottom, or on a composer it would cover; its window takes the
   height that is left above it. */
.kt-v2-dock-stack {
  top: var(--kt-v2-window-top, 0.5rem);
  bottom: calc(var(--kt-v2-dock-floor, 5.75rem) + 0.25rem);
}
.kt-v2-window {
  margin-bottom: calc(0.5rem + var(--kt-v2-window-lift, 0px));
  margin-right: var(--kt-v2-window-right, 0px);
}
.kt-v2-window-enter-active,
.kt-v2-window-leave-active {
  transition:
    opacity 0.14s ease,
    transform 0.18s ease;
}
.kt-v2-window-enter-from,
.kt-v2-window-leave-to {
  opacity: 0;
  transform: translateY(8px);
}
@media (prefers-reduced-motion: reduce) {
  .kt-v2-window-enter-active,
  .kt-v2-window-leave-active {
    transition: none;
  }
}
/* The dock's height with a little air above and below it. It is told to the composer alone: what
   the whole column inherits is worked out anew for every row of the conversation. */
.kt-v2-dock-row :deep(.kt-v2-composer-pad) {
  --kt-v2-dock-row: calc(2.75rem / var(--chat-text, 1));
}
</style>
