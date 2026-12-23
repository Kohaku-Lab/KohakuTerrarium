<template>
  <CatalogPanel :initial-tab="tab.view || (tab.kind === 'extensions' ? 'modules' : 'browse')" :tab-request="tab.viewRequest || 0" />
</template>

<script setup>
// The Library tab: marketplace, installed packages and the modules they contribute.
// An `extensions` tab (from an older layout) opens it on the modules list.
import CatalogPanel from "@/features/catalog/CatalogTab.vue"

defineProps({ tab: { type: Object, required: true } })
</script>
