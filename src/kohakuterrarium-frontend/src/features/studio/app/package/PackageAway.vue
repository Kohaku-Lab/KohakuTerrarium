<template>
  <div class="flex flex-col gap-2 kt-text-body text-warm-700 dark:text-warm-200" data-test="package-away">
    <p>{{ t("studioApp.away.how") }}</p>
    <button v-for="line in lines" :key="line" type="button" class="kt-v2-card px-3 py-2 flex items-center gap-2 text-left font-mono kt-text-caption hover:border-iolite/60" :title="t('studioApp.wiring.copy')" @click="copy(line)">
      <span class="flex-1 min-w-0 break-all">{{ line }}</span>
      <span class="i-carbon-copy text-warm-500 shrink-0" />
    </button>
    <p class="kt-text-caption text-warm-500">{{ t("studioApp.away.page") }}</p>
    <p v-if="brings.length" class="kt-text-caption text-warm-500" data-test="package-brings">{{ t("studioApp.away.brings", { names: brings.join(", ") }) }}</p>
    <p v-if="needs.length" class="kt-text-caption text-amber-shadow dark:text-amber-light" data-test="package-needs">{{ t("studioApp.away.needs", { names: needs.join(", ") }) }}</p>
  </div>
</template>

<script setup>
import { computed } from "vue"
import { ElMessage } from "element-plus"

import { useCopy } from "@/platform/clipboard/useCopy"
import { useI18n } from "@/platform/i18n/i18n"

/** How the package in the folder `root` gets to another computer, which packages come with it, and what else it needs there. */
const props = defineProps({
  root: { type: String, required: true },
  needs: { type: Array, default: () => [] },
  brings: { type: Array, default: () => [] },
})

const { t } = useI18n()
const { copy: copyText } = useCopy()

const folder = computed(() => props.root.split(/[\\/]/).filter(Boolean).pop())
const lines = computed(() => [props.root, `kt install ./${folder.value}`])

async function copy(text) {
  if (await copyText(text)) ElMessage.success(t("studioApp.overview.copied", { ref: text }))
}
</script>
