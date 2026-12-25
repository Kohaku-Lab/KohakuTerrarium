<template>
  <div class="flex flex-col gap-2">
    <input v-model="search" type="text" class="kt-v2-edge h-9 px-3 border rounded-lg bg-[var(--v2-card)] kt-text-body text-warm-800 dark:text-warm-100 outline-none focus:border-iolite" :placeholder="t('part.pick.search')" :aria-label="t('part.pick.search')" data-test="tool-pick-search" />
    <ul class="m-0 p-0 list-none max-h-72 overflow-y-auto">
      <li v-for="tool in found" :key="tool.name">
        <button type="button" class="w-full px-2 py-1.5 rounded-lg text-left hover:bg-iolite/10" :data-test="`tool-pick-${tool.name}`" @click="$emit('pick', tool.name)">
          <span class="block font-mono kt-text-code text-warm-800 dark:text-warm-100">{{ tool.name }}</span>
          <span class="block truncate kt-text-caption text-warm-500">{{ describe(tool) }}</span>
        </button>
      </li>
      <li v-if="!found.length" class="px-2 py-1.5 kt-text-caption text-warm-500">{{ t("part.pick.none") }}</li>
    </ul>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from "vue"

import { useStudioCatalogStore } from "@/features/studio/store/catalog"
import { useI18n } from "@/platform/i18n/i18n"

/** The tools there are, to choose one that is not `taken`. */
const props = defineProps({ taken: { type: Array, default: () => [] } })
defineEmits(["pick"])

const { t, describe } = useI18n()
const catalog = useStudioCatalogStore()
const search = ref("")
const found = computed(() => {
  const words = search.value.trim().toLowerCase()
  return catalog.tools.filter((one) => !props.taken.includes(one.name) && `${one.name} ${describe(one)}`.toLowerCase().includes(words))
})
onMounted(() => catalog.tools.length || catalog.fetchAll())
</script>
