<template>
  <li v-if="question" class="py-1.5" data-test="symbiont-question-row">
    <UIEventBlock :message="question" @reply="({ actionId, values }) => $emit('answer', question.eventId, actionId, values)" />
  </li>
  <li v-else-if="view.side === 'user'" class="py-1.5 flex flex-col items-end gap-1.5" data-test="symbiont-user">
    <template v-for="file in entry.files || []" :key="file.url">
      <MediaImage v-if="SHOWN.includes(file.mime)" class="max-w-[85%]" :src="file.url" :name="file.name" :alt="file.name" />
      <GivenFile v-else class="!max-w-[85%]" :file="{ ...file, path: file.url }" data-test="symbiont-file" />
    </template>
    <p v-if="view.text" class="m-0 max-w-[85%] px-3.5 py-2 rounded-2xl rounded-br-md bg-iolite/12 kt-text-body text-warm-800 dark:text-warm-100 whitespace-pre-line break-words select-text" :title="time">
      <template v-if="answered"
        ><span class="block kt-text-caption text-warm-500">{{ answered.title }}</span
        >→ {{ answered.text }}</template
      ><template v-else>{{ view.text }}</template>
    </p>
  </li>
  <li v-else-if="view.side === 'told'" class="py-1.5 min-w-0" data-test="symbiont-told">
    <MarkdownRenderer class="kt-text-body text-warm-800 dark:text-warm-100 select-text" :content="view.text" breaks :title="time" />
  </li>
  <li v-else class="py-1 flex items-start gap-2 kt-text-body text-warm-600 dark:text-warm-400" :data-test="`symbiont-${entry.kind}`">
    <span :class="[view.icon, entry.kind === 'failed' ? 'text-coral' : '']" class="mt-[3px] shrink-0" />
    <span class="min-w-0 flex-1 break-words">
      <button v-if="place" type="button" class="kt-tap-around max-w-full align-bottom truncate text-iolite dark:text-iolite-light hover:underline" data-test="symbiont-session" @click="$emit('open', view.session)">{{ place }}</button>
      <span v-if="place"> · </span><a v-if="view.page" :href="`/?open=${view.page}`" class="kt-tap-around text-iolite dark:text-iolite-light hover:underline" data-test="symbiont-set">{{ said[0] }}</a
      ><template v-else>{{ said[0] }}</template
      ><button v-if="said.length > 1" type="button" class="kt-tap-around max-w-full align-bottom truncate text-iolite dark:text-iolite-light hover:underline" data-test="symbiont-session" @click="$emit('open', view.session)">{{ view.who }}</button>{{ said[1] }}
      <button v-if="view.text" type="button" class="w-full text-left whitespace-pre-line select-text text-warm-700 dark:text-warm-300" :class="open ? 'block' : 'line-clamp-2'" :aria-expanded="open" @click="open = !open">{{ view.text }}</button>
    </span>
    <time class="shrink-0 pt-px font-mono kt-text-caption tabular-nums">{{ time }}</time>
  </li>
</template>

<script setup>
import { computed, ref } from "vue"

import { changedText } from "@/state/settings/changedText"
import { clockTime, shown } from "@/features/symbionts/model/timeline"
import MarkdownRenderer from "@/features/markdown/MarkdownRenderer.vue"
import { MediaImage } from "@/features/markdown/media/MediaPreview"
import { PICTURE_TYPES as SHOWN } from "@/features/chat/composer/chatAttachments"
import GivenFile from "@/features/chat/message/given/GivenFile.vue"
import UIEventBlock from "@/features/chat/message/UIEventBlock.vue"
import { answerIn } from "@/features/questions/model"
import { useI18n } from "@/platform/i18n/i18n"

/** One entry: words between the user and the agent, its `question`, or one line of what it did or heard. */
const props = defineProps({ entry: { type: Object, required: true }, titles: { type: Object, required: true }, question: { type: Object, default: null } })
defineEmits(["open", "answer"])

const { t } = useI18n()
const open = ref(false)
const view = computed(() => {
  const entry = props.entry
  return shown(entry.do === "set" ? { ...entry, text: changedText(entry, t) } : entry)
})
const answered = computed(() => (props.entry.kind === "answered" ? answerIn(props.entry.text, t) : null))
const session = computed(() => view.value.title || props.titles[view.value.session] || view.value.session)
// A session of one creature has its name: it is said once, inside the sentence.
const once = computed(() => !!view.value.session && session.value === view.value.who)
const place = computed(() => (once.value ? "" : session.value))
const said = computed(() => t(`symbionts.${view.value.label}`, { ...props.entry, who: once.value ? "\n" : view.value.who }).split("\n"))
const time = computed(() => clockTime(props.entry.at))
</script>
