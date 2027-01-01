<template>
  <el-dropdown trigger="click" :persistent="false" @command="run">
    <button type="button" class="btn-icon !w-7 !h-7" :aria-label="`${t('settings.models.actions')}: ${model.name}`" data-row-more data-model-menu><span class="i-carbon-overflow-menu-horizontal" /></button>
    <template #dropdown>
      <el-dropdown-menu>
        <el-dropdown-item v-if="usable && !uses.includes('default')" command="default">{{ t("settings.models.setAsDefault") }}</el-dropdown-item>
        <el-dropdown-item v-if="usable && !uses.includes('compaction')" command="compaction">{{ t("settings.models.setForCompaction") }}</el-dropdown-item>
        <el-dropdown-item command="duplicate" data-action="clone">{{ t("settings.models.clone") }}</el-dropdown-item>
        <el-dropdown-item v-if="mark" command="remove" divided class="!text-coral" data-action="delete">{{ t(mark === "changed" ? "settings.models.restore" : "common.delete") }}</el-dropdown-item>
      </el-dropdown-menu>
    </template>
  </el-dropdown>
</template>

<script setup>
import { computed } from "vue"

import { markOf } from "@/features/settings/models/presetModel"
import { useI18n } from "@/platform/i18n/i18n"

/** What can be done with a model besides opening it. */
const props = defineProps({
  model: { type: Object, required: true },
  uses: { type: Array, default: () => [] },
  usable: { type: Boolean, default: true },
})
const emit = defineEmits(["use", "duplicate", "remove"])

const { t } = useI18n()
const mark = computed(() => markOf(props.model))
const run = (command) => (["default", "compaction"].includes(command) ? emit("use", command) : emit(command))
</script>
