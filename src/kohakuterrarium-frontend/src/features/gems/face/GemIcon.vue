<template>
  <GemFace :look="gem?.look" :state="state" :size="18" part="head" still />
</template>

<script setup>
import { computed } from "vue"

import GemFace from "@/features/gems/face/GemFace.vue"
import { useGemsStore } from "@/features/gems/store/gems"

/** The head of a Gem on its tab, in the colour of what it does. */
const props = defineProps({ tabId: { type: String, required: true } })
const gems = useGemsStore()
const gem = computed(() => gems.byId(props.tabId.replace(/^gem:?/, "")))
const state = computed(() => gem.value?.state || "waiting")
</script>
