<template>
  <div class="kt-v2-card overflow-hidden" data-test="setup-starter"><OfferRow :offer="offer" :begin="begin" /></div>
</template>

<script setup>
import OfferRow from "@/features/setup/offers/OfferRow.vue"
import { useInstalls } from "@/state/setup/installs"

/** The ready-made creatures of kt-biome beside the ways to a first model; once asked for they are a row of what KT installs. */
defineProps({ offer: { type: Object, required: true } })
const { begin } = useInstalls()
</script>
