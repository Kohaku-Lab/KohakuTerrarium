<template>
  <FoldOut :title="t('studio.creature.advanced.compact')" icon="i-carbon-collapse-all" :count="active ? 1 : 0">
    <div class="flex flex-col gap-3">
      <KField :label="t('studio.compact.enable')">
        <KCheckbox :model-value="enabled" :label="t('studio.compact.enableHint')" @update:model-value="onEnableToggle" />
      </KField>

      <template v-if="enabled">
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <KField :label="t('studio.compact.maxTokens')" :hint="t('studio.compact.maxTokensHint')">
            <KInput :model-value="numStr(compact?.max_tokens)" type="number" placeholder="auto" @update:model-value="onNum('max_tokens', $event)" />
          </KField>
          <KField :label="t('studio.compact.threshold')" :hint="t('studio.compact.thresholdHint')">
            <KInput :model-value="numStr(compact?.threshold)" type="number" placeholder="0.8" @update:model-value="onNum('threshold', $event)" />
          </KField>
          <KField :label="t('studio.compact.atMost')" :hint="t('studio.compact.atMostHint')">
            <KInput :model-value="numStr(compact?.at_most)" type="number" @update:model-value="onNum('at_most', $event)" />
          </KField>
          <KField :label="t('studio.compact.target')" :hint="t('studio.compact.targetHint')">
            <KInput :model-value="numStr(compact?.target)" type="number" placeholder="0.5" @update:model-value="onNum('target', $event)" />
          </KField>
          <KField :label="t('studio.compact.keepRecentTurns')">
            <KInput :model-value="numStr(compact?.keep_recent_turns)" type="number" placeholder="8" @update:model-value="onNum('keep_recent_turns', $event)" />
          </KField>
          <KField :label="t('compactIdle.title')" :hint="t('compactIdle.creatureHint')">
            <KInput :model-value="numStr(compact?.when_idle)" type="number" @update:model-value="onNum('when_idle', $event)" />
          </KField>
        </div>
        <KField :label="t('compactModel.title')" :hint="t('compactModel.hint')">
          <ModelChoice :value="compact?.compact_model || ''" :options="modelOptions" :save="onModel" :label="t('compactModel.title')" />
        </KField>
      </template>
    </div>
  </FoldOut>
</template>

<script setup>
import { computed } from "vue"

import ModelChoice from "@/features/models/choice/ModelChoice.vue"
import KCheckbox from "@/features/studio/common/KCheckbox.vue"
import KField from "@/features/studio/common/KField.vue"
import KInput from "@/features/studio/common/KInput.vue"
import { useI18n } from "@/platform/i18n/i18n"

import FoldOut from "./FoldOut.vue"

const { t } = useI18n()

const props = defineProps({
  compact: { type: Object, default: null },
})

const emit = defineEmits(["patch"])

// Compaction is on unless the config switches it off.
const enabled = computed(() => props.compact?.enabled !== false)
const active = computed(() => props.compact && Object.keys(props.compact).length > 0)

const modelOptions = computed(() => [
  { value: "", label: t("compactModel.asInSettings") },
  { value: "inherit", label: t("compactModel.own") },
])

function onModel(model) {
  emit("patch", "compact_model", model || undefined)
  return model
}

function numStr(v) {
  if (v == null) return ""
  return String(v)
}

function onEnableToggle(checked) {
  emit("patch", "enabled", checked ? undefined : false)
}

function onNum(key, value) {
  if (value === "") {
    emit("patch", key, undefined)
    return
  }
  const n = Number(value)
  emit("patch", key, Number.isFinite(n) ? n : undefined)
}
</script>
