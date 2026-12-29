<template>
  <li class="kt-v2-line group border-b last:border-b-0 py-2" :data-test="`book-line-${line.id}`">
    <form v-if="editing" @submit.prevent="save(began)">
      <textarea ref="field" v-model="draft" rows="3" :class="FIELD" :aria-label="t('gems.book.change')" @keydown.enter.exact.prevent="$event.isComposing || save(began)" @keydown.esc.stop.prevent="stop" />
      <div v-if="newer" class="mt-1 rounded border border-amber/50 bg-amber/5 px-2 py-1.5 kt-text-caption text-warm-700 dark:text-warm-200" role="alert" data-test="book-newer">
        {{ t("gems.book.newer") }}<span class="block mt-1 text-warm-600 dark:text-warm-300 break-words">{{ newer.text }}</span>
      </div>
      <p v-else-if="gone" class="m-0 mt-1 kt-text-caption text-warm-600 dark:text-warm-400" role="status" data-test="book-gone">{{ t("gems.book.gone") }}</p>
      <div class="mt-1 flex justify-end gap-1">
        <button type="button" :class="[ACT, 'text-warm-600 dark:text-warm-300']" @click="stop">{{ t(newer ? "gems.book.theirs" : "common.cancel") }}</button>
        <button type="submit" :class="[ACT, 'text-iolite dark:text-iolite-light disabled:opacity-40']" :disabled="!draft.trim()" data-test="book-save" @click.prevent="save(newer ? newer.text : began)">{{ t(newer ? "gems.book.mine" : "common.save") }}</button>
      </div>
    </form>
    <div v-else class="flex items-start gap-1">
      <span class="flex-1 min-w-0">
        <span class="block kt-text-body leading-[1.1875rem] text-warm-800 dark:text-warm-100 break-words">{{ line.text }}</span>
        <span v-if="line.due" class="flex items-center gap-1 kt-text-caption text-warm-700 dark:text-warm-200" data-test="book-due"><span class="i-carbon-calendar shrink-0" />{{ dueName(line.due, t, locale.locale) }}</span>
        <span class="block kt-text-caption text-warm-600 dark:text-warm-400 break-words"
          >{{ about
          }}<template v-if="from">
            · <button type="button" class="kt-tap-around text-left text-iolite dark:text-iolite-light hover:underline" data-test="book-from" @click="$emit('open', line.from.session)">{{ from }}</button></template
          ><template v-if="line.before">
            · <button type="button" class="kt-tap-around underline decoration-dotted underline-offset-2 hover:text-warm-800 dark:hover:text-warm-100" :aria-expanded="showsBefore" data-test="book-before" @click="showsBefore = !showsBefore">{{ t("gems.book.before") }}</button></template
          ></span
        >
        <span v-if="line.before && showsBefore" class="block mt-0.5 pl-2 border-l-2 kt-v2-line kt-text-caption text-warm-600 dark:text-warm-400 break-words" data-test="book-before-text">{{ before }}</span>
      </span>
      <span class="shrink-0 flex md:opacity-0 [@media(pointer:coarse)]:!opacity-100 [@media(pointer:coarse)]:gap-3 group-hover:opacity-100 group-focus-within:opacity-100">
        <button type="button" :class="ICON" :title="t('gems.book.change')" :aria-label="`${t('gems.book.change')}: ${line.text}`" data-test="book-edit" @click="edit"><span class="i-carbon-edit" /></button>
        <button type="button" :class="ICON" :title="t('common.remove')" :aria-label="`${t('common.remove')}: ${line.text}`" data-test="book-remove" @click="$emit('remove', line)"><span class="i-carbon-close" /></button>
      </span>
    </div>
  </li>
</template>

<script setup>
import { computed, nextTick, ref } from "vue"

import { dayName, daysAway, dueName } from "@/state/gems/times"
import { useLocaleStore } from "@/platform/i18n/locale"
import { useI18n } from "@/platform/i18n/i18n"

/** One line of the book about the user: what it says, the day it speaks of, when it was written, who wrote it, the conversation it comes from and what it said before. */
const props = defineProps({
  line: { type: Object, required: true },
  // The saved name of the session this page shows.
  home: { type: String, default: "" },
  // `(line, text, was)` saves it and gives what `useBook().act` gives.
  write: { type: Function, required: true },
  // Somebody took it out while the user changes it here.
  gone: { type: Boolean, default: false },
})
// `editing` says whether the user changes it now.
const emit = defineEmits(["remove", "open", "editing"])

const FIELD = "kt-v2-card kt-v2-b block w-full px-2 py-1.5 !rounded-lg border resize-none outline-none focus:!border-iolite kt-text-body text-warm-800 dark:text-warm-100"
const ACT = "h-7 px-2 rounded kt-text-body hover:bg-warm-200/60 dark:hover:bg-warm-800"
const ICON = "kt-tap-around w-6 h-6 flex items-center justify-center rounded text-warm-500 hover:text-warm-800 dark:hover:text-warm-100"

const { t } = useI18n()
const locale = useLocaleStore()
const about = computed(() => [dayName(props.line.at, t, locale.locale), props.line.by?.name || t("gems.book.you")].join(" · "))

/** The conversation it comes from, in words; "" for the talk of today that stands on this page. */
const from = computed(() => {
  const { by, from, at } = props.line
  if (!from) return ""
  if (from.session === props.home) return daysAway(new Date(at * 1000), new Date()) === 0 ? "" : t("gems.book.talk")
  if (!from.title) return t("gems.book.from")
  return from.title === by?.name ? t("gems.book.talkWith", { name: from.title }) : t("gems.book.fromNamed", { title: from.title })
})

const showsBefore = ref(false)
const before = computed(() => {
  const { text, due } = props.line.before
  return [text, due && dueName(due, t, locale.locale)].filter(Boolean).join(" · ")
})

const field = ref(null)
const editing = ref(false)
const draft = ref("")
const newer = ref(null)
// What it said when the user began, which another may change meanwhile.
let began = ""
async function edit() {
  began = draft.value = props.line.text
  newer.value = null
  editing.value = true
  emit("editing", true)
  await nextTick()
  field.value?.focus()
}
function stop() {
  editing.value = false
  emit("editing", false)
}
async function save(was) {
  const text = draft.value.trim()
  if (!text) return
  const answer = await props.write(props.line, text, was)
  if (answer?.newer) newer.value = answer.newer
  else if (answer) stop()
}
</script>
