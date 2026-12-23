<template>
  <PromptSheet v-if="reading" :key="reading.key" :item="reading" :session="waiting.sessionName(reading.sessionId)" :depth="2" @close="close" @back="readingKey = ''" @answer="(id, values) => answer(reading, id, values)" />
  <AppSheet v-else :title="t('touch.waiting.title', { n: openCount(items) })" test-id="waiting-sheet" @close="close">
    <section v-for="group in groups" :key="group.id" class="pb-2">
      <button type="button" class="w-full min-h-11 flex items-center gap-2 px-4 text-left text-[13px] text-warm-600 dark:text-warm-400 active:bg-warm-200/60 dark:active:bg-warm-800" data-test="waiting-session" @click="waiting.show(group.items[0])">
        <span class="flex-1 min-w-0 truncate">{{ group.items.every((item) => item.who === group.name) ? "" : group.name }}</span>
        <span class="shrink-0 whitespace-nowrap text-iolite dark:text-iolite-light">{{ t("touch.waiting.goTo") }}</span>
      </button>
      <template v-for="item in group.items" :key="item.key">
        <PromptCard v-if="item.message" class="mx-3 mb-3" :item="item" @read="readingKey = item.key" @answer="(id, values) => answer(item, id, values)" />
        <WaitingRow v-else :item="item" @click="waiting.show(item)" />
      </template>
    </section>
  </AppSheet>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import AppSheet from "@/components/common/sheet/AppSheet.vue"
import PromptCard from "@/components/shell/touch/waiting/PromptCard.vue"
import PromptSheet from "@/components/shell/touch/waiting/PromptSheet.vue"
import WaitingRow from "@/components/shell/touch/waiting/WaitingRow.vue"
import { openCount } from "@/components/shell/touch/waiting/model"
import { useWaiting } from "@/components/shell/touch/waiting/useWaiting"
import { useI18n } from "@/utils/i18n"

/** Everything that waits for the user, by session, answered here; it closes with the last answer. */
const { t } = useI18n()
const waiting = useWaiting()
const items = waiting.items
const readingKey = ref("")
const reading = computed(() => items.value.find((item) => item.key === readingKey.value) || null)
const groups = computed(() => {
  const bySession = new Map()
  for (const item of items.value) {
    if (!bySession.has(item.sessionId)) {
      bySession.set(item.sessionId, { id: item.sessionId, name: waiting.sessionName(item.sessionId), items: [] })
    }
    bySession.get(item.sessionId).items.push(item)
  }
  return [...bySession.values()]
})

function close() {
  waiting.open.value = false
}

function answer(item, id, values) {
  if (waiting.answer(item, id, values)) readingKey.value = ""
}

watch(
  () => items.value.length,
  (n) => n || close(),
)
</script>
