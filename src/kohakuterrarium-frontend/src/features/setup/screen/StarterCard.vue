<template>
  <div class="kt-v2-card overflow-hidden" data-test="setup-starter"><OfferRow :offer="offer" @taken="setup.view.starter = $event" /></div>
</template>

<script setup>
import OfferRow from "@/features/setup/offers/OfferRow.vue"
import { setup } from "@/state/setup/state"

/** The ready-made creatures of kt-biome beside the ways to a first model. */
defineProps({ offer: { type: Object, required: true } })
</script>
