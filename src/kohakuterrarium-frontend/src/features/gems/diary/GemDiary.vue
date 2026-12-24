<template>
  <div data-test="gem-diary">
    <p v-if="loaded && !entries.length" class="m-0 py-10 text-center kt-text-body text-warm-600 dark:text-warm-400">
      {{ t(working ? "gems.diary.first" : "gems.diary.empty") }}<button v-if="working" type="button" class="block mx-auto mt-2" :class="LINK" data-test="gem-watch" @click="$emit('watch')">{{ t("gems.diary.watch") }}</button>
    </p>
    <section v-for="day in days" :key="day.key" class="mb-5">
      <h2 class="first-letter:uppercase m-0 mb-1 kt-text-micro font-semibold tracking-[0.05em] text-warm-600 dark:text-warm-400">{{ day.label }}</h2>
      <ol class="m-0 p-0 list-none">
        <DiaryRow v-for="row in day.rows" :key="row.key" :entry="row.entry || row.quiet[0]" :quiet="row.quiet ? row : null" :unopened="unopened" @open="$emit('open', $event)" @file="$emit('file', $event)" />
      </ol>
    </section>
    <button v-if="more" type="button" class="h-9 px-3 rounded-lg kt-text-body text-iolite hover:bg-iolite/10" data-test="gem-older" @click="$emit('older')">{{ t("gems.diary.older") }}</button>
  </div>
</template>

<script setup>
import { computed } from "vue"

import DiaryRow from "@/features/gems/diary/DiaryRow.vue"
import { diaryDays } from "@/features/gems/model/diary"
import { LINK } from "@/features/gems/setup/words"
import { useLocaleStore } from "@/platform/i18n/locale"
import { useI18n } from "@/platform/i18n/i18n"

/** What the Gem did at each wake, by day; wakes that found nothing take one line together. */
const props = defineProps({
  entries: { type: Array, required: true },
  more: { type: Boolean, default: false },
  working: { type: Boolean, default: false },
  loaded: { type: Boolean, default: true },
  // Results the user had not seen when the page was opened.
  unopened: { type: Set, required: true },
})
// `watch` asks for the conversation in which it works.
defineEmits(["open", "file", "older", "watch"])

const { t } = useI18n()
const locale = useLocaleStore()
const days = computed(() => diaryDays(props.entries, t, locale.locale))
</script>
