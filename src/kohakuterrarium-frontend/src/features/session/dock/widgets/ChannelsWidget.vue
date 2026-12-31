<template>
  <div class="h-full min-h-0 overflow-y-auto py-1" data-test="v2-widget-channels">
    <div v-if="!rows.length" class="px-3 py-6 text-center kt-text-caption text-warm-400">{{ rosterPending(ctx.instance.value) ? it("common.loading") : t("widget.channels.empty") }}</div>
    <div v-for="r in rows" :key="r.key" v-bind="order.row(r.name)" class="group relative flex items-start gap-2.5 px-3 py-2 hover:bg-warm-200/60 dark:hover:bg-warm-800/60" :class="[ctx.chat.activeTab === r.key ? 'bg-aquamarine/5' : '', order.dragged.value === r.name ? 'opacity-50' : '']">
      <DropLine :side="order.line(r.name)" />
      <span class="text-aquamarine-shadow dark:text-aquamarine-light font-semibold leading-5 shrink-0">#</span>
      <button class="min-w-0 flex-1 text-left" aria-keyshortcuts="Alt+ArrowUp Alt+ArrowDown" @click="open(r)">
        <div class="flex items-center gap-1.5 kt-text-body text-warm-800 dark:text-warm-100 min-w-0">
          <InlineName class="truncate font-medium" :value="r.name" :disabled="!ctx.canRenameChannel(r)" :rename="(name) => ctx.renameChannel(r, name)" />
          <span v-if="r.unread" class="px-1.5 rounded-full bg-amber-shadow text-white kt-text-micro leading-4 font-bold shrink-0">{{ rooms.newMark(ctx.sessionId.value, r.name, r.unread) }}</span>
        </div>
        <div class="kt-text-caption text-warm-400 truncate">{{ preview(r) || t("widget.channels.members", { n: r.members }) }}</div>
        <div v-if="mode === 'side'" class="mt-1 flex flex-wrap gap-1">
          <span v-for="name in r.senders" :key="`s:${name}`" class="px-1.5 rounded bg-aquamarine/15 kt-text-micro text-aquamarine-shadow dark:text-aquamarine-light">↑ {{ name }}</span>
          <span v-for="name in r.listeners" :key="`l:${name}`" class="kt-v2-b px-1.5 rounded border border-aquamarine/40 kt-text-micro text-warm-500">↓ {{ name }}</span>
        </div>
      </button>
      <button class="h-6 w-6 flex items-center justify-center rounded text-warm-400 hover:text-iolite hover:bg-iolite/10 shrink-0" :title="t('widget.channels.peek')" :data-test="`v2-channel-peek-${r.name}`" @click="peek(r)"><span class="i-carbon-side-panel-open rotate-180" /></button>
    </div>
    <span class="sr-only" role="status">{{ order.said.value }}</span>
  </div>
</template>

<script setup>
import { computed } from "vue"

import InlineName from "@/design/InlineName.vue"
import DropLine from "@/design/marks/DropLine.vue"
import { lineOf } from "@/features/chat/room/rows"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useOwnOrder } from "@/features/session/model/useOwnOrder"
import { rosterPending } from "@/state/sessions/members/creatures"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { channelRows } from "@/features/session/model/widgets/widgetData"
import { useI18n } from "@/platform/i18n/i18n"
import { useRoomsStore } from "@/state/rooms/rooms"

/** Designed channels of the session: unread, last message, members; open one in chat, peek at it beside chat, or drag it to its place. */
defineProps({ mode: { type: String, default: "widget" } })

const ctx = useSessionV2()
const rooms = useRoomsStore()
const t = useV2T()
const { t: it } = useI18n()

const rows = computed(() => channelRows(ctx.instance.value, ctx.chat.unreadCounts || {}))
const order = useOwnOrder(ctx, "channels", () => rows.value.map(({ name }) => ({ id: name, name })))

// The tail message of a loaded channel conversation (one array read per row).
function preview(r) {
  const list = ctx.chat.messagesByTab?.[r.key]
  const last = list?.[list.length - 1]
  if (!last) return ""
  const text = typeof last.content === "string" ? last.content : ""
  return text ? t("widget.channels.last", { sender: last.sender || "?", text: lineOf(text, t).slice(0, 120) }) : ""
}

function open(r) {
  ctx.chat.openTab(r.key)
  ctx.setTab("chat")
  ctx.closeWidget()
}

function peek(r) {
  ctx.closeWidget()
  ctx.openSide("peek", { key: r.key })
}
</script>
