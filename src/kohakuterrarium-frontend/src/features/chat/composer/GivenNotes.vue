<template>
  <ul v-if="notes.length" class="kt-given-notes basis-full m-0 p-0 list-none flex flex-col gap-0.5 kt-text-caption text-warm-500" role="status" data-test="given-notes">
    <li v-for="note in notes" :key="note.missing" class="break-words" :class="note.missing === 'converter' ? 'flex flex-wrap items-center gap-x-2 gap-y-1' : ''">
      {{ t(`chat.given.${note.missing}`, { ...note, name: namesOf(note.names) }) }}
      <GetConverter v-if="note.missing === 'converter'" :node="chat?.machineOfTab?.(tab) || ''" :size-mb="rules.converter_mb" />
    </li>
  </ul>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import { givenNotes } from "@/features/chat/composer/whatIsGiven"
import GetConverter from "@/features/converter/GetConverter.vue"
import { useI18n } from "@/platform/i18n/i18n"

/** What the creature of conversation `tab` will not get of the attached files, one sentence for each kind. */
const props = defineProps({
  attachments: { type: Array, required: true },
  chat: { type: Object, default: null },
  tab: { type: String, default: "" },
  // Told to an agent outside KT that is in no conversation: it opens every file at its place.
  byPlace: { type: Boolean, default: false },
})

const { t } = useI18n()
const NAMED = 2
const BY_PLACE = { pictures: false, opens: true }
const notes = ref([])
const isChannel = computed(() => props.tab.startsWith("ch:"))
// In a channel each listener has a model of its own.
const rules = computed(() => (props.byPlace ? BY_PLACE : isChannel.value ? null : props.chat?.modelByTab?.[props.tab]?.given) || {})

const namesOf = (names) => names.slice(0, NAMED).join(", ") + (names.length > NAMED ? ` +${names.length - NAMED}` : "")

let asked = 0
watch(
  () => [props.attachments, rules.value],
  async () => {
    const mine = ++asked
    const found = await givenNotes(props.attachments, rules.value, { saves: !isChannel.value, takesAny: props.byPlace }).catch(() => [])
    if (mine === asked) notes.value = found
  },
  { immediate: true },
)
</script>
