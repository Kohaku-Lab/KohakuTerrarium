<template>
  <div data-test="gem-diary">
    <button v-if="more" type="button" class="block mx-auto h-9 px-3 rounded-lg kt-text-body text-iolite dark:text-iolite-light hover:bg-iolite/10" data-test="gem-older" @click="$emit('older')">{{ t("gems.diary.older") }}</button>
    <p v-if="loaded && !entries.length" class="m-0 py-10 text-center kt-text-body text-warm-600 dark:text-warm-400">{{ t(working ? "gems.diary.first" : "gems.diary.empty") }}</p>
    <ol class="m-0 p-0 list-none flex flex-col gap-5">
      <template v-for="(item, i) in items" :key="keyOf(item)">
        <li v-if="dayHeading(item, items[i - 1], t, locale.locale)"><StreamMark :day="dayHeading(item, items[i - 1], t, locale.locale)" /></li>
        <li><QuietRow v-if="item.quiet" :row="item" /><DiaryRow v-else :entry="item.entry" :at="item.at" :why="item.entry.why" :open="open.has(item.entry.seq)" :unopened="unopened" @toggle="toggle(item.entry.seq)" :say-blocked="sayBlocked" @open="$emit('open', $event)" @file="$emit('file', $event)" @say="$emit('say', $event)" /></li>
      </template>
    </ol>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import DiaryRow from "@/features/gems/diary/DiaryRow.vue"
import QuietRow from "@/features/gems/diary/QuietRow.vue"
import StreamMark from "@/features/gems/diary/StreamMark.vue"
import { dayHeading, streamOf } from "@/features/gems/model/stream"
import { useLocaleStore } from "@/platform/i18n/locale"
import { useI18n } from "@/platform/i18n/i18n"

/** Only what the Gems did at its wakes, oldest first; those of a day that found nothing take one line. */
const props = defineProps({
  // Oldest first.
  entries: { type: Array, required: true },
  more: { type: Boolean, default: false },
  working: { type: Boolean, default: false },
  loaded: { type: Boolean, default: true },
  // Results the user had not seen when the page was opened.
  unopened: { type: Set, required: true },
  sayBlocked: { type: String, default: "" },
})
defineEmits(["open", "file", "older", "say"])

const { t } = useI18n()
const locale = useLocaleStore()
const items = computed(() => streamOf([], props.entries))
const keyOf = (item) => (item.quiet ? `quiet:${item.quiet[0].seq}` : item.entry.seq)
const open = ref(new Set())
function toggle(seq) {
  const now = new Set(open.value)
  now.delete(seq) || now.add(seq)
  open.value = now
}
</script>
