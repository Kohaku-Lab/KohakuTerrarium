<template>
  <el-dialog :model-value="true" :title="t('computer.licence.title')" width="min(42rem, calc(100vw - 2rem))" align-center append-to-body @close="$emit('close')">
    <div class="flex flex-col gap-3" data-test="computer-licence">
      <p class="kt-text-body text-warm-600 dark:text-warm-300">{{ t("computer.licence.why") }}</p>
      <div class="max-h-[50vh] overflow-y-auto rounded-lg border border-solid border-warm-200 dark:border-warm-700 px-4 py-3" tabindex="0" data-test="computer-licence-text">
        <p v-for="(line, index) in lines" :key="index" class="kt-text-caption mb-2 text-warm-600 dark:text-warm-300 whitespace-pre-line break-words">{{ line }}</p>
      </div>
    </div>
    <template #footer>
      <div class="flex justify-end gap-2">
        <KButton data-action="refuse-licence" @click="$emit('close')">{{ t("common.cancel") }}</KButton>
        <KButton variant="primary" data-action="accept-licence" @click="$emit('accept')">{{ t("computer.licence.accept") }}</KButton>
      </div>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed } from "vue"
import { ElDialog } from "element-plus"

import KButton from "@/design/ActionButton.vue"
import { useI18n } from "@/platform/i18n/i18n"

/** Terms of others that come before setting a place up; accepting them starts it. */
const props = defineProps({ licences: { type: Array, required: true } })
defineEmits(["accept", "close"])

const { t } = useI18n()
const lines = computed(() => props.licences.flatMap((licence) => licence.text.split(/\n\s*\n/)))
</script>
