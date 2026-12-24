<template>
  <fieldset class="border-0 p-0 m-0 min-w-0 flex flex-col gap-2" data-test="kind-choice">
    <legend class="p-0 kt-text-caption text-warm-400 mb-1">{{ t("kinds.title") }}</legend>
    <label v-for="option in OPTIONS" :key="option.kind" class="flex items-start gap-2 rounded-lg border border-solid px-3 py-2 cursor-pointer" :class="form.kind === option.kind ? 'border-iolite bg-iolite/5' : 'border-warm-200 dark:border-warm-700'">
      <input v-model="form.kind" type="radio" :name="name" :value="option.kind" class="mt-0.5 accent-iolite" :data-test="`kind-${option.kind}`" />
      <span class="min-w-0">
        <span class="block font-medium text-warm-700 dark:text-warm-200">{{ t(option.label) }}</span>
        <span class="block kt-text-caption text-warm-500">{{ t(option.hint) }}</span>
      </span>
    </label>
    <div v-if="form.kind === LIMITED" class="flex flex-col gap-1">
      <label :for="`${name}-folders`" class="kt-text-body text-warm-400">{{ t("kinds.folders") }}</label>
      <el-input :id="`${name}-folders`" v-model="form.folders" type="textarea" :autosize="{ minRows: 2, maxRows: 8 }" class="font-mono" spellcheck="false" :placeholder="t('kinds.example')" data-test="kind-folders" />
      <p class="kt-text-caption text-warm-400">{{ t("kinds.foldersHint") }}</p>
    </div>
  </fieldset>
</template>

<script setup>
import { useId } from "vue"
import { ElInput } from "element-plus"

import { LIMITED, TRUSTED } from "@/features/accounts/admin/accountKind"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/accountsTexts"

/** The one choice an administrator makes for an account; the form is ``kindForm()``. */
const form = defineModel({ type: Object, required: true })
const { t } = useI18n()
const name = useId()

const OPTIONS = [
  { kind: TRUSTED, label: "kinds.trusted", hint: "kinds.trustedHint" },
  { kind: LIMITED, label: "kinds.limited", hint: "kinds.limitedHint" },
]
</script>
