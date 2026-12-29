<template>
  <div class="flex flex-wrap items-center gap-x-2 gap-y-1 kt-text-caption text-warm-600 dark:text-warm-300" data-test="key-row">
    <span class="i-carbon-password shrink-0" aria-hidden="true" />
    <span :id="label" class="shrink-0 font-medium">{{ t("keys.key") }}</span>
    <el-select :model-value="chosen" size="small" class="!flex-1 !min-w-40" :disabled="keys.busy.value" :aria-labelledby="label" data-test="key-choice" @change="keys.choose($event === FOLLOW ? '' : $event)">
      <el-option :value="FOLLOW" :label="follow" />
      <el-option v-for="one in rows" :key="one.id" :value="one.id" :label="one.label" />
    </el-select>
    <p v-if="keys.error.value" class="m-0 basis-full text-coral-shadow dark:text-coral-light break-words" role="alert">{{ t("keys.failed", { error: keys.error.value }) }}</p>
  </div>
</template>

<script setup>
import { computed, useId } from "vue"
import { ElOption, ElSelect } from "element-plus"

import { keyName, keyState } from "@/features/models/keys/keyState"
import { useI18n } from "@/platform/i18n/i18n"

/** Which key of its provider a creature uses first, beside its model; `keys` is of `useCreatureKeys`. */
const props = defineProps({ keys: { type: Object, required: true } })

const FOLLOW = "follow"
const { t } = useI18n()
const label = useId()

const told = computed(() => props.keys.told.value)
const chosen = computed(() => (told.value.whose === "here" ? told.value.wanted : FOLLOW))
const follow = computed(() => t(told.value.whose === "creature" ? "keys.asCreature" : "keys.asSettings"))
const rows = computed(() => told.value.keys.map((one) => ({ id: one.id, label: [keyName(one.name, t), keyState(one, t).text].filter(Boolean).join(" · ") })))
</script>
