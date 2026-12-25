<template>
  <div class="flex items-center gap-3 kt-text-body shrink-0">
    <component :is="studioLink" :creature="creature" />
    <label v-if="names.length > 1" class="flex items-center gap-2 text-warm-500">
      <span>{{ t("set.creature") }}</span>
      <el-select :model-value="modelValue" size="small" class="!w-44" data-test="v2-settings-creature" @change="$emit('update:modelValue', $event)">
        <el-option v-for="name in names" :key="name" :label="name" :value="name" />
      </el-select>
    </label>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { creatureNames } from "@/features/session/model/settings/settingsModel"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useV2T } from "@/features/session/model/v2Strings"
import { studioLink } from "@/features/shell/rail/studioDoor"

/** Which creature a per-creature settings section edits, when there are several, and the way to its files. */
const props = defineProps({ modelValue: { type: String, default: null } })
defineEmits(["update:modelValue"])

const t = useV2T()
const session = useSessionV2()
const names = computed(() => creatureNames(session.instance.value))
const creature = computed(() => (session.instance.value?.creatures || []).find((one) => [one.name, one.creature_id].includes(props.modelValue)))
</script>
