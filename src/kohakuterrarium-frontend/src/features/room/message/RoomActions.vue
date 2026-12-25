<template>
  <AppSheet v-if="!anchor" :title="mine ? t('room.you') : row.sender" test-id="room-message-sheet" @close="room.closeMenu()" @back="room.closeMenu()">
    <div class="room-said" data-test="room-said">
      <time>{{ momentOf(row, locale) }}</time>
      <MarkdownRenderer class="room-said__text" :content="inLanguage(readableOf(row), t)" breaks :origin="origin" />
    </div>
    <button v-for="action in actions" :key="action.id" type="button" class="w-full min-h-[50px] flex items-center gap-3 px-4 border-0 bg-transparent text-left kt-text-emphasis text-warm-800 dark:text-warm-100 active:bg-warm-200/60 dark:active:bg-warm-800" :data-test="`room-act-${action.id}`" @click="run(action)">
      <span :class="action.icon" class="w-5 text-center kt-text-title text-warm-500 shrink-0">{{ action.sign }}</span
      >{{ action.label }}
    </button>
  </AppSheet>
  <div v-else ref="backdropEl" class="fixed inset-0 z-[60]" @click.stop="room.closeMenu()" @contextmenu.prevent.stop="room.closeMenu()">
    <div ref="menuEl" class="room-menu kt-v2-float kt-v2-edge absolute min-w-48 max-w-72 p-1 rounded-xl border shadow-lg kt-text-body" :aria-label="mine ? t('room.you') : row.sender" role="menu" data-test="room-menu" @click.stop @contextmenu.prevent.stop>
      <button v-for="action in actions" :key="action.id" type="button" role="menuitem" class="w-full min-h-8 flex items-center gap-2.5 px-2.5 rounded-lg border-0 bg-transparent text-left text-warm-800 dark:text-warm-100 hover:bg-warm-200/60 dark:hover:bg-warm-800" :data-test="`room-act-${action.id}`" @click="run(action)">
        <span :class="action.icon" class="w-4 text-center text-warm-500 shrink-0">{{ action.sign }}</span
        ><span class="truncate">{{ action.label }}</span>
      </button>
    </div>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import { useFloatingMenu } from "@/design/menu/useFloatingMenu"
import AppSheet from "@/design/sheet/AppSheet.vue"
import MarkdownRenderer from "@/features/chat/markdown/MarkdownRenderer.vue"
import { useRoom } from "@/features/room/model/room"
import { inLanguage, isMine, momentOf, readableOf } from "@/features/room/model/rows"
import { useV2T } from "@/features/session/model/v2Strings"
import { useI18n } from "@/platform/i18n/i18n"

/** What can be done with one message: a menu at the pointer, on a touch screen a sheet that also shows the text to select from. */
const t = useV2T()
const { locale } = useI18n()
const room = useRoom()
const origin = window.location.origin
const row = room.menu.value.row
const anchor = room.menu.value.anchor
const mine = isMine(row)
const decided = room.isDecided(row)
const actions = computed(() => {
  const found = [{ id: "reply", icon: "i-carbon-reply", label: t("room.reply"), run: () => room.replyTo(row) }]
  if (!mine) found.push({ id: "mention", sign: "@", label: row.sender, run: () => room.insertName(row.sender) })
  found.push({ id: "decide", icon: "i-carbon-checkmark-outline", label: t(decided ? "room.undecide" : "room.decide"), run: () => room.decide(row, !decided) })
  found.push({ id: "copy", icon: "i-carbon-copy", label: t("room.copy"), run: () => room.copy(row) })
  if (!mine) found.push({ id: "open", icon: "i-carbon-chat", label: t("room.openChat", { name: row.sender }), run: () => room.openCreature(row.sender) })
  const worker = mine ? null : room.workerNamed(row.sender)
  if (worker) found.push({ id: "stop", icon: "i-carbon-stop-outline", label: t("room.stop", { name: worker.name }), run: () => room.stop(worker) })
  return found
})

const backdropEl = ref(null)
const menuEl = ref(null)
if (anchor) useFloatingMenu({ backdropEl, menuEl, anchor: () => anchor, onClose: () => room.closeMenu() })

function run(action) {
  room.closeMenu()
  action.run()
}
</script>

<style scoped>
.room-said {
  max-height: 40vh;
  overflow-y: auto;
  padding: 0.75rem 1rem;
  border-bottom: 1px solid var(--kg-line);
  color: var(--kg-text);
  font-size: var(--kt-fs-emphasis);
  line-height: 1.6;
}
.room-said time {
  color: var(--kg-muted);
  font-size: var(--kt-fs-body);
}
.room-said__text {
  margin-top: 0.25rem;
  user-select: text;
  -webkit-user-select: text;
}
</style>
