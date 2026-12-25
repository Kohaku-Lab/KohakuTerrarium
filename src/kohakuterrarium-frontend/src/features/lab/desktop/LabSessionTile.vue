<template>
  <div class="kt-lab-tile kt-v2-card !rounded-lg relative flex flex-col overflow-hidden text-left cursor-pointer select-none" :class="session.status === 'error' ? 'kt-lab-tile--error' : ''" :data-test="`lab-tile-${session.id}`" @click="$emit('focus', session.id)" @contextmenu.prevent.stop="openMenu(contextMenuAnchor($event))">
    <RowButton :aria-label="[name, digest?.summary].filter(Boolean).join('. ')" data-test="lab-tile-look" />
    <header class="shrink-0 flex items-center gap-2 [@media(pointer:coarse)]:gap-x-1.5 pl-3 pr-1.5 [@media(pointer:coarse)]:pr-0 [@media(pointer:coarse)]:min-h-11" :style="{ height: `${TILE.head / 16}rem` }">
      <CreatureMark v-if="session.outage" state="outage" />
      <span v-else-if="session.counts.busy" class="i-carbon-circle-dash animate-spin text-aquamarine shrink-0" />
      <CreatureMark v-else-if="session.counts.asks" state="waiting" />
      <span v-else class="w-2 h-2 rounded-full shrink-0" :class="statusStyle(session.status).dot" />
      <span class="flex-1 min-w-0 truncate" :class="digest?.title ? 'kt-text-body font-medium text-warm-800 dark:text-warm-100' : 'kt-text-caption text-warm-500'" :title="beside" data-test="lab-tile-name">{{ beside }}</span>
      <span v-if="startedBy" class="shrink-0 max-w-40 truncate kt-text-micro px-1.5 rounded bg-taaffeite/10 text-taaffeite-shadow dark:text-taaffeite-light" data-test="lab-tile-started-by">{{ t("symbionts.startedBy", { name: startedBy }) }}</span>
      <button v-if="failed.length" type="button" class="shrink-0 kt-text-micro px-1.5 rounded bg-coral/10 text-coral-shadow dark:text-coral-light hover:underline" :title="failed.join(', ')" data-test="lab-tile-failed" @click.stop="waiting.show({ sessionId: session.id, who: failed[0] })">{{ t("lab.session.errors", { n: failed.length }) }}</button>
      <span class="shrink-0 flex items-center gap-1.5 kt-text-caption font-mono text-warm-500" :title="countsTitle" data-test="lab-tile-counts">
        <span class="flex items-center gap-0.5"><span class="i-carbon-bot kt-text-body" />{{ session.size }}</span>
        <span v-if="session.counts.busy" class="flex items-center gap-0.5 text-aquamarine-shadow dark:text-aquamarine-light"><span class="w-1.5 h-1.5 rounded-full bg-aquamarine" />{{ session.counts.busy }}</span>
      </span>
      <span v-if="news" class="shrink-0 min-w-4 px-1.5 rounded-full bg-amber-shadow text-white kt-text-micro leading-4 font-bold text-center" :title="t('touch.lab.newInRooms', { n: news })" data-test="lab-new-count">{{ news }}</span>
      <span v-if="!session.counts.busy && digest?.lastActive" class="shrink-0 kt-text-caption text-warm-500" data-test="lab-tile-when">{{ whenLabel(digest.lastActive, t) }}</span>
      <button type="button" class="shrink-0 h-7 px-2 rounded-md flex items-center gap-1 kt-text-body text-iolite dark:text-iolite-light hover:bg-iolite/10" :title="t('lab.session.open')" :aria-label="`${t('lab.session.chat')}: ${name}`" data-test="lab-tile-open" @click.stop="$emit('open', session)"><span class="i-carbon-chat" />{{ t("lab.session.chat") }}</button>
      <button type="button" class="shrink-0 w-7 h-7 rounded-md flex items-center justify-center text-warm-400 hover:text-warm-700 dark:hover:text-warm-200 hover:bg-warm-200/60 dark:hover:bg-warm-800" :title="t('lab.session.more')" :aria-label="`${t('lab.session.more')}: ${name}`" data-test="lab-tile-more" @click.stop="openMenu(buttonMenuAnchor($event))"><span class="i-carbon-overflow-menu-horizontal" /></button>
    </header>
    <div class="shrink-0 flex items-start gap-1 pl-1.5 [@media(pointer:coarse)]:pl-3 pr-3 min-w-0" :style="{ minHeight: `${TILE.summary / 16}rem` }" data-test="lab-tile-summary">
      <button v-if="session.savedName" type="button" class="kt-tap-around shrink-0 w-5 h-[1.125rem] flex items-center justify-center rounded text-warm-400 hover:text-iolite hover:bg-iolite/10" :aria-expanded="open" :title="quoteWords" :aria-label="`${quoteWords}: ${name}`" data-test="lab-tile-expand" @click.stop="open = !open"><span :class="open ? 'i-carbon-chevron-down' : 'i-carbon-chevron-right'" /></button>
      <span v-else class="shrink-0 w-5" />
      <div class="min-w-0">
        <p v-if="digest?.summary" class="m-0 kt-text-body leading-[1.125rem]" :class="[digest.title ? 'text-warm-600 dark:text-warm-300' : 'text-warm-800 dark:text-warm-100', asks.length || room ? 'truncate' : 'break-words line-clamp-2']" :title="digest.summary" data-test="lab-tile-text">{{ digest.summary }}</p>
        <p v-if="room && !asks.length" class="m-0 kt-text-body leading-[1.125rem] text-warm-600 dark:text-warm-300 break-words" :class="digest?.summary ? 'line-clamp-1' : 'line-clamp-2'"><RoomLine :room="room" /></p>
        <p v-else-if="!asks.length && !digest?.summary" class="m-0 kt-text-caption leading-[1.125rem] text-warm-400">{{ t("lab.session.noSummary") }}</p>
        <WaitingLine v-if="asks.length" :asks="asks" :name="name" class="max-w-full kt-text-body leading-[1.125rem]" @pick="waiting.show" />
      </div>
    </div>
    <div v-if="open" class="kt-v2-line shrink-0 border-t px-3 py-2.5 cursor-auto" data-test="lab-tile-quote" @click.stop>
      <HistoryQuote :session-key="session.savedName" :limit="2" />
    </div>
    <div v-if="graphHeight" ref="graphEl" class="kt-lab-tile-graph kt-v2-line shrink-0 border-t" :style="{ height: `${graphHeight}px` }" data-test="lab-tile-graph">
      <LabMiniGraph v-if="near" :session="session" :width="380" :height="graphHeight" :active="active" />
    </div>
  </div>
</template>

<script setup>
import { computed, ref, toRef } from "vue"

import CreatureMark from "@/design/CreatureMark.vue"
import RowButton from "@/design/RowButton.vue"
import { statusStyle } from "@/features/session/model/creatureStatus"
import { TILE, nameBeside } from "@/features/lab/model/labSessions"
import { whenLabel } from "@/features/history/list/historyRows"
import LabMiniGraph from "@/features/lab/shared/LabMiniGraph.vue"
import { asksOf } from "@/features/shell/waiting/asks"
import WaitingLine from "@/features/shell/waiting/WaitingLine.vue"
import RoomLine from "@/features/lab/shared/RoomLine.vue"
import { useRoomsStore } from "@/features/room/store/rooms"
import HistoryQuote from "@/features/history/list/HistoryQuote.vue"
import { useWaiting } from "@/features/shell/waiting/useWaiting"
import { buttonMenuAnchor, contextMenuAnchor } from "@/design/menu/useFloatingMenu"
import { useNearView } from "@/design/dom/useNearView"
import { useConversationsStore } from "@/features/shell/store/conversations"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * One running session: the name the user gave it in the hand of a headline (else, small, its name, or who is in it where the summary is that), status, counts, a failure that leads to its creature, and
 * when a resting one was last active in the head; what it is
 * about (its saved summary), what was said last in the channels of a team and who asks the user what under it, with a
 * chevron that quotes its latest messages; its graph in miniature,
 * `graphHeight` px high (0 shows none) and drawn only near the visible part of
 * `scroller`. Click or Enter looks inside; Chat opens its chat tab; ⋯ or
 * right-click opens its menu.
 */
const props = defineProps({
  session: { type: Object, required: true },
  active: { type: Boolean, default: false },
  digest: { type: Object, default: null },
  graphHeight: { type: Number, default: TILE.graph },
  scroller: { type: Object, default: null },
})
const emit = defineEmits(["focus", "open", "menu"])

const { t } = useI18n()
const open = ref(false)
const quoteWords = computed(() => t(open.value ? "lab.history.hideQuote" : "lab.history.showQuote"))
const graphEl = ref(null)
const near = useNearView(graphEl, toRef(props, "scroller"))
const name = computed(() => props.session.name)
const beside = computed(() => nameBeside(props.session, props.digest?.summary))
const conversations = useConversationsStore()
const startedBy = computed(() => conversations.liveRows.find((row) => row.runtime_id === props.session.id)?.started_by || "")
const waiting = useWaiting()
const rooms = useRoomsStore()
const room = computed(() => rooms.newestOf(props.session.id))
const news = computed(() => rooms.newIn(props.session.id))
const asks = computed(() => asksOf(waiting.all.value, props.session.id))
const failed = computed(() => (props.session.creatures || []).filter((c) => c.status === "error").map((c) => c.name))
const countsTitle = computed(() => [t("lab.count.creatures", { n: props.session.size }), props.session.counts.busy ? t("lab.count.working", { n: props.session.counts.busy }) : "", props.session.counts.away ? t("machine.countAway", { n: props.session.counts.away }) : "", props.session.hosts.length > 1 ? t("lab.count.machines", { n: props.session.hosts.length }) : ""].filter(Boolean).join(" · "))

function openMenu(anchor) {
  emit("menu", { id: props.session.id, ...anchor })
}
</script>

<style scoped>
.kt-lab-tile:hover,
.kt-lab-tile:has(> .kt-row-button:focus-visible) {
  border-color: rgb(90 79 207 / 0.45);
}
.kt-lab-tile--error {
  border-color: rgb(212 107 107 / 0.5);
}
.kt-lab-tile-graph {
  background-color: var(--v2-canvas);
  background-image: radial-gradient(rgb(160 154 146 / 0.35) 1px, transparent 1px);
  background-size: 14px 14px;
}
</style>
