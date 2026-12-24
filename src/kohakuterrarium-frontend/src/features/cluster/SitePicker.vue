<template>
  <div v-if="cluster.showPickers || isGone" class="flex items-center gap-2 kt-text-caption">
    <label class="text-warm-500 shrink-0">{{ label }}</label>
    <select :aria-label="label" :value="modelValue" class="px-2 py-1 rounded border border-warm-300 dark:border-warm-700 bg-warm-50 dark:bg-warm-900 text-warm-700 dark:text-warm-200 focus:outline-none focus:border-iolite" @change="$emit('update:modelValue', $event.target.value)">
      <option v-if="isGone" :value="modelValue" disabled>{{ t("site.select") }}</option>
      <option v-for="site in cluster.sites" :key="site.nodeId" :value="site.nodeId">
        {{ machineName(site.nodeId, t) }}
      </option>
    </select>
  </div>
</template>

<script setup>
import { computed, watch } from "vue"
import { machineName } from "@/features/cluster/machineName"
import { useClusterStore } from "@/features/cluster/store/cluster"
import { useI18n } from "@/platform/i18n/i18n"

const props = defineProps({
  /** Selected node_id; falls back to "_host". */
  modelValue: { type: String, default: "_host" },
  label: { type: String, default: "" },
  /** Whether work will run there: a machine that leaves is then no longer chosen. */
  executionTarget: { type: Boolean, default: false },
})
const emit = defineEmits(["update:modelValue"])

const cluster = useClusterStore()
const { t } = useI18n()
/** The chosen machine is not there: a choice is asked for, never redirected. */
const isGone = computed(() => props.executionTarget && cluster.isCluster && !cluster.getSite(props.modelValue))

watch(
  isGone,
  (gone) => {
    if (gone && props.modelValue) emit("update:modelValue", "")
  },
  { immediate: true },
)
</script>
