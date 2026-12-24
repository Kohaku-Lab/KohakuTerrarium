<template>
  <GemFace :look="gem?.look" :state="state" :size="18" />
</template>

<script setup>
import { computed } from "vue"

import GemFace from "@/features/gems/face/GemFace.vue"
import { useGemsStore } from "@/features/gems/store/gems"

/** The face of a Gems on its tab, in the colour of what it does. */
const props = defineProps({ tabId: { type: String, required: true } })
const gems = useGemsStore()
const gem = computed(() => gems.byId(props.tabId.replace(/^gem:?/, "")))
const state = computed(() => gem.value?.state || "waiting")
</script>
