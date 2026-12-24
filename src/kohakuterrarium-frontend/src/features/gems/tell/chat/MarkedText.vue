<template>
  <span
    ><template v-for="(part, k) in stepParts(text)" :key="k"
      ><a v-if="part.href" :href="part.href" target="_blank" rel="noopener noreferrer" class="text-iolite dark:text-iolite-light">{{ part.text }}</a
      ><strong v-else-if="part.bold" class="font-medium">{{ part.text }}</strong
      ><template v-else>{{ part.text }}</template></template
    ></span
  >
</template>

<script setup>
import { stepParts } from "@/features/gems/tell/chat/steps"

/** A sentence of a chat app, with its links and what is bold in it. */
defineProps({ text: { type: String, required: true } })
</script>
