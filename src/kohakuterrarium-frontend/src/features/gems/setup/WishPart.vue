<template>
  <div class="flex flex-col gap-1.5">
    <label class="flex flex-col gap-1.5">
      <span :class="LABEL">{{ t("gems.setup.purpose") }}</span>
      <el-input v-model="draft.purpose" type="textarea" :autosize="{ minRows: 2, maxRows: 8 }" data-test="gem-purpose" />
    </label>
    <div class="flex flex-wrap gap-1.5">
      <button v-for="wish in wishes" :key="wish.id" type="button" class="kt-v2-card kt-v2-b min-h-8 max-md:min-h-10 px-2.5 py-1 rounded-md border kt-text-body text-left" :class="wish.said ? '!border-iolite !bg-iolite/6 text-warm-800 dark:text-warm-100' : 'text-warm-700 dark:text-warm-300 hover:bg-warm-200/60 dark:hover:bg-warm-800/40'" :aria-pressed="wish.said" :data-test="`gem-wish-${wish.id}`" @click="toggle(wish)">{{ wish.text }}</button>
    </div>
    <span :class="HINT">{{ t("gems.setup.purposeHint") }}</span>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { HINT, LABEL } from "@/design/settings/formText"
import { useI18n } from "@/platform/i18n/i18n"

/** What the user would like the Gem to help with, with examples that a press writes down. */
const draft = defineModel("draft", { type: Object, required: true })

const { t } = useI18n()
const lines = computed(() => draft.value.purpose.split("\n"))
const wishes = computed(() =>
  ["promises", "watch", "projects", "bills", "talk"].map((id) => {
    const text = t(`gems.setup.wish.${id}`)
    return { id, text, said: lines.value.some((line) => line.trim() === text) }
  }),
)

/** Writes the example on a line of its own, or takes that line away again. */
function toggle({ text, said }) {
  const others = lines.value.filter((line) => line.trim() !== text)
  draft.value.purpose = [...others, ...(said ? [] : [text])].join("\n").trim()
}
</script>
