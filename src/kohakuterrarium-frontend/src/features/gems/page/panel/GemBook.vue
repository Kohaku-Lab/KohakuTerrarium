<template>
  <section v-if="there" data-test="gem-book">
    <h2 class="m-0 mb-1 kt-text-caption font-semibold tracking-[0.05em] text-warm-600 dark:text-warm-400">{{ t("gems.book.title") }}</h2>
    <p class="m-0 mb-1 kt-text-caption text-warm-600 dark:text-warm-400">{{ t(filled.length ? "gems.book.shared" : "gems.book.empty") }}</p>
    <p v-if="error" class="m-0 my-1 kt-text-body text-coral-shadow dark:text-coral-light break-words" role="alert">{{ error }}</p>
    <p v-if="removed" class="m-0 my-1 kt-text-caption text-warm-600 dark:text-warm-400" role="status">
      {{ t("gems.book.removed") }} <button type="button" class="kt-tap-around text-iolite dark:text-iolite-light hover:underline" data-test="book-undo" @click="undo">{{ t("gems.book.undo") }}</button>
    </p>
    <details v-for="(page, at) in filled" :key="page.id" class="kt-v2-line border-b last:border-b-0" :open="at === 0" :data-test="`book-page-${page.id}`">
      <FoldSummary class="py-2 kt-text-body font-medium"
        >{{ page.title }}<span class="ml-1.5 kt-text-caption font-normal text-warm-500">{{ page.lines.length }}</span></FoldSummary
      >
      <ul class="m-0 p-0 pb-1 list-none">
        <BookLine v-for="line in page.lines" :key="line.id" :line="line" :home="home" :write="write" @remove="remove" @open="$emit('open', $event)" />
      </ul>
    </details>
  </section>
</template>

<script setup>
import { computed, ref } from "vue"

import FoldSummary from "@/design/FoldSummary.vue"
import BookLine from "@/features/gems/page/panel/BookLine.vue"
import { useBook } from "@/features/gems/store/useBook"
import { bookAPI } from "@/state/gems/book"
import { useI18n } from "@/platform/i18n/i18n"

/** What all Gems know of the user, by subject, to read, change and take out. `open` gives the session a line comes from. */
defineProps({
  // The saved name of the session this page shows.
  home: { type: String, default: "" },
})
defineEmits(["open"])

const { t } = useI18n()
const { pages, there, error, act } = useBook()
const filled = computed(() => pages.value.filter((page) => page.lines.length))

const write = (line, text, was) => act(bookAPI.change(line.id, { text, was }))
const removed = ref("")
async function remove(line) {
  if (await act(bookAPI.remove(line.id))) removed.value = line.id
}
async function undo() {
  if (await act(bookAPI.restore(removed.value))) removed.value = ""
}
</script>
