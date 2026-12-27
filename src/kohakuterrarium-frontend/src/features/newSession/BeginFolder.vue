<template>
  <div class="flex flex-col gap-2">
    <button v-for="row in rows" :key="row.path" type="button" class="kt-v2-edge kt-v2-panel w-full min-h-11 px-3 py-2 rounded-lg border flex items-center gap-2.5 text-left kt-text-body" :class="picked === row.path ? '!border-iolite text-iolite dark:text-iolite-light' : 'text-warm-700 dark:text-warm-200 hover:border-iolite/50'" :aria-pressed="picked === row.path" :disabled="disabled" :data-test="row.test" @click="$emit('pick', row.path)">
      <span :class="picked === row.path ? 'i-carbon-checkmark' : row.icon" class="shrink-0" aria-hidden="true" />
      <span class="min-w-0"
        ><span class="block font-medium truncate">{{ row.name }}</span
        ><span class="block kt-text-caption leading-5 text-warm-500 break-words">{{ row.hint }}</span></span
      >
    </button>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { useI18n } from "@/platform/i18n/i18n"

/** Folders to begin in: the `projects` worked in last, then `practice` for who only wants to try. */
const props = defineProps({
  practice: { type: String, required: true },
  projects: { type: Array, default: () => [] },
  picked: { type: String, default: "" },
  disabled: { type: Boolean, default: false },
})
defineEmits(["pick"])

const SHOWN = 3
const { t } = useI18n()
const rows = computed(() => {
  const known = props.projects.filter((one) => one.path !== props.practice)
  const latest = [...known].sort((a, b) => (b.last_active || "").localeCompare(a.last_active || "")).slice(0, SHOWN)
  const asRow = ({ name, path }) => ({ path, name, hint: path, icon: "i-carbon-folder", test: "new-project" })
  const practice = { path: props.practice, name: t("lab.new.practice"), hint: t("lab.new.practiceHint"), icon: "i-carbon-education", test: "new-practice" }
  return [...latest.map(asRow), practice]
})
</script>
