<template>
  <div>
    <div class="st-tile"><span :class="icon" aria-hidden="true" /></div>
    <h2 class="kt-text-title font-medium font-mono [overflow-wrap:anywhere]">{{ name }}</h2>
    <p v-if="about" class="st-mute kt-text-caption mt-1 [overflow-wrap:anywhere]">{{ about }}</p>
    <p v-else class="st-mute kt-text-caption mt-1" data-test="design-part-unsaid">
      {{ t("part.unsaid") }}
      <button v-if="write" type="button" class="st-link kt-tap-around" data-test="design-part-say" @click="write">{{ t("part.unsaid.write") }}</button>
    </p>
  </div>
</template>

<script setup>
import { useI18n } from "@/platform/i18n/i18n"

/** A part of a creature in the middle of its stage, with what it is for or an offer to say it. */
defineProps({
  icon: { type: String, required: true },
  name: { type: String, required: true },
  about: { type: String, default: "" },
  /** Begins the sentence it lacks; null for a part whose words are not changed here. */
  write: { type: Function, default: null },
})

const { t } = useI18n()
</script>
