<template>
  <div class="flex flex-col gap-4">
    <label class="flex flex-col gap-1.5">
      <span :class="LABEL">{{ t("gems.setup.name") }}</span>
      <el-input v-model="draft.name" maxlength="40" data-test="gem-name" />
    </label>
    <LookChoice v-model="draft.look" :name="draft.name" />
  </div>
</template>

<script setup>
import LookChoice from "@/features/gems/setup/LookChoice.vue"
import { LABEL } from "@/features/gems/setup/words"
import { useI18n } from "@/platform/i18n/i18n"

/** Who the Gem is: its name and its look. */
const draft = defineModel("draft", { type: Object, required: true })
const { t } = useI18n()
</script>
