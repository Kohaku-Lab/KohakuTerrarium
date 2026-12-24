<template>
  <KeptPlace id="gems" :count="gemRows" :expected="1" :touch="touch"><GemRows :touch="touch" /></KeptPlace>
  <KeptPlace id="symbionts" :count="symbiontRows" :touch="touch"><SymbiontRows :touch="touch" /></KeptPlace>
</template>

<script setup>
import { computed, ref } from "vue"

import KeptPlace from "@/features/shell/rail/KeptPlace.vue"
import { GemRows } from "@/features/gems/lazy"
import { useGemsStore } from "@/features/gems/store/gems"
import { SymbiontRows } from "@/features/symbionts/lazy"
import { useSymbiontsStore } from "@/features/symbionts/store/symbionts"
import { loadView } from "@/platform/pageVersion/lazyView"

/** The rows of the Gems and of the agents that manage KT, above everything else in the Lab. */
defineProps({ touch: { type: Boolean, default: false } })

const gems = useGemsStore()
const symbionts = useSymbiontsStore()

/** Whether the code that draws `view` is here, or never will be. */
function arrived(view) {
  const here = ref(false)
  const done = () => (here.value = true)
  loadView(view).then(done, done)
  return here
}
const gemsArrived = arrived(GemRows)
const symbiontsArrived = arrived(SymbiontRows)

const gemRows = computed(() => {
  if (!gemsArrived.value || !(gems.loaded || gems.missing)) return null
  return gems.missing ? 0 : Math.max(1, gems.gems.length)
})
const symbiontRows = computed(() => (symbiontsArrived.value && symbionts.loaded ? symbionts.here.length : null))
</script>
