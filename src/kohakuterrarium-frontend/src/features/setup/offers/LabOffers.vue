<template>
  <div v-if="settled && told.length" class="kt-v2-card !rounded-lg shrink-0 w-full divide-y divide-[var(--v2-line)]" data-test="lab-offers">
    <OfferRow v-for="offer in told" :key="offer.package" :offer="offer" mentioned @taken="taken.add(offer.package)" @away="away(offer)" />
  </div>
</template>

<script setup>
import { ElMessage } from "element-plus"
import { computed, reactive, ref, watch } from "vue"

import OfferRow from "@/features/setup/offers/OfferRow.vue"
import { setupAPI } from "@/state/setup/setupApi"
import { setup, unfinished, wasFine } from "@/state/setup/state"
import { asksWay } from "@/features/setup/way"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useHostsStore } from "@/platform/hosts/hosts"
import { useLocaleStore } from "@/platform/i18n/locale"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

/**
 * The packages KT recommends and this host lacks, for whoever may install them, each until
 * it is taken or put away. The first run has them in its own screen, and the question how to begin goes before them.
 */
const shown = ref([])
// Those installed here a moment ago stay to say so.
const taken = reactive(new Set())
const fine = wasFine()
const settled = computed(() => Boolean(setup.view || fine) && !unfinished(setup.view) && !setup.view?.beginning && !asksWay(setup.view))

// What is being installed has a line of its own.
const told = computed(() => shown.value.filter((one) => taken.has(one.package) || !setup.view?.installs?.some((row) => row.package === one.package)))

let asked = 0
async function load() {
  const mine = ++asked
  // A host from before this has none.
  const { offers } = await setupAPI.offers().catch(() => ({ offers: [] }))
  if (mine !== asked) return
  const stay = shown.value.filter((one) => taken.has(one.package))
  shown.value = [...stay, ...offers.filter((one) => !taken.has(one.package))]
}

async function away(offer) {
  try {
    if (!taken.has(offer.package)) await setupAPI.putAway(offer.package)
  } catch (err) {
    return void ElMessage.error(apiErrorDetail(err))
  }
  taken.delete(offer.package)
  shown.value = shown.value.filter((one) => one.package !== offer.package)
}

watch([() => useHostsStore().activeHostId, () => useLocaleStore().locale], load, { immediate: true })
useServerChanged(["packages"], load)
</script>
