<template>
  <span class="[overflow-wrap:anywhere]" data-test="history-said"
    ><template v-for="(part, i) in parts" :key="i"
      ><mark v-if="part.hit" class="bg-transparent font-semibold text-iolite dark:text-iolite-light">{{ part.text }}</mark
      ><template v-else>{{ part.text }}</template></template
    ></span
  >
</template>

<script setup>
import { computed } from "vue"

import { shownText } from "@/features/canvas/everywhere/shownText"
import { wordsOf } from "@/features/history/list/searchedWords"
import { plainLine } from "@/state/message/plainText"

/** A part of what was said in a session, with the words of the `search` marked in it. */
const props = defineProps({
  text: { type: String, required: true },
  search: { type: String, default: "" },
})

const words = computed(() => wordsOf(props.search))
const parts = computed(() => (words.value.length ? shownText({ kind: "doc", excerpt: props.text, in_text: words.value }) : [{ text: plainLine(props.text) }]))
</script>
