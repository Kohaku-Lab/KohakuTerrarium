<template>
  <div class="shrink-0 flex flex-wrap items-center gap-1.5 px-3 pb-2" data-test="drive-filters">
    <el-input :model-value="filters.text" size="small" class="flex-1 !min-w-32" clearable :placeholder="t('list.filter')" data-test="drive-filter-text" @update:model-value="set('text', $event)" />
    <el-select :model-value="filters.status" size="small" class="!w-32" multiple collapse-tags clearable :placeholder="t('field.status')" data-test="drive-filter-status" @update:model-value="set('status', $event)">
      <el-option v-for="s in DRIVE_STATUSES" :key="s" :value="s" :label="words.status(s)" />
    </el-select>
    <el-select v-if="store.kinds.length > 1 || filters.kind.length" :model-value="filters.kind" size="small" class="!w-28" multiple collapse-tags clearable :placeholder="t('field.kind')" data-test="drive-filter-kind" @update:model-value="set('kind', $event)">
      <el-option v-for="k in store.kinds" :key="k" :value="k" :label="k" />
    </el-select>
    <el-select v-if="creatures.length > 1 || filters.assignee" :model-value="filters.assignee" size="small" class="!w-32" clearable :empty-values="['', null, undefined]" :placeholder="t('field.assignee')" data-test="drive-filter-assignee" @update:model-value="set('assignee', $event || '')">
      <el-option v-for="c in creatures" :key="c.creature_id" :value="c.creature_id" :label="c.name || c.creature_id" />
    </el-select>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { useDriveText } from "@/features/drives/store/useDriveText"
import { DRIVE_STATUSES } from "@/features/drives/store/driveStatus"

/** What the pinned Drives view shows: a text, statuses, kinds and one creature's drives. The store keeps the choice. */
const props = defineProps({
  store: { type: Object, required: true },
  creatures: { type: Array, default: () => [] },
})

const words = useDriveText()
const { t } = words
const filters = computed(() => props.store.filters)
const set = (key, value) => props.store.setFilter(key, value)
</script>
