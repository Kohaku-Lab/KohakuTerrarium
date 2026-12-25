<template>
  <div v-if="shown" class="kt-v2-card overflow-hidden" data-test="setup-starter"><OfferRow :offer="offer" @taken="setup.view.starter = $event" /></div>
</template>

<script setup>
import OfferRow from "@/features/setup/offers/OfferRow.vue"
import { setup } from "@/features/setup/state"

/** The ready-made creatures of kt-biome beside the ways to a model; `again`: only while they are not here yet. */
const props = defineProps({
  offer: { type: Object, required: true },
  again: { type: Boolean, default: false },
})
const shown = !props.again || props.offer.state !== "installed"
</script>
