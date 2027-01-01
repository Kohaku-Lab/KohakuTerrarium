<template>
  <div ref="cardEl" class="kt-v2 kt-v2-canvas fixed inset-0 z-[1900] overflow-y-auto flex kt-safe [--kt-safe-pad:1rem]" role="dialog" aria-modal="true" :aria-label="title" data-test="lost-computer">
    <section class="kt-tap m-auto max-sm:mt-[6vh] w-full max-w-[26rem] flex flex-col gap-5">
      <header class="flex flex-col items-center gap-3 text-center">
        <span class="w-12 h-12 rounded-2xl flex items-center justify-center bg-iolite/12 text-iolite dark:text-iolite-light"><span class="i-carbon-cloud-offline text-2xl" aria-hidden="true" /></span>
        <h1 class="m-0 kt-text-title leading-6 font-semibold text-warm-800 dark:text-warm-100 text-balance break-words">{{ title }}</h1>
        <p class="m-0 kt-text-caption text-warm-500 break-all">{{ shownAddress(lostComputer.url) }}</p>
      </header>
      <div class="kt-v2-float kt-v2-edge rounded-2xl border p-5 flex flex-col gap-4">
        <p :class="HINT">{{ t(lostComputer.unpaired ? "appPlace.unpaired.hint" : "appPlace.lost") }}</p>
        <button v-if="lostComputer.unpaired" type="button" :class="PRIMARY" data-test="lost-scan" @click="openList('scan')"><span class="i-carbon-qr-code" aria-hidden="true" />{{ t("appPlace.scan.start") }}</button>
        <button type="button" :class="lostComputer.unpaired ? SECONDARY : PRIMARY" data-test="lost-again" @click="openComputer(lostComputer)">{{ t("hosts.gate.again") }}</button>
        <button type="button" :class="SECONDARY" data-test="lost-stay" @click="stayOnPhone"><span class="i-carbon-mobile" aria-hidden="true" />{{ t("appPlace.stay") }}</button>
      </div>
      <footer class="flex justify-center">
        <button type="button" :class="LINK" data-test="lost-list" @click="openList('list')">{{ t("appPlace.others") }}</button>
      </footer>
    </section>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from "vue"

import { useLayer } from "@/design/dom/useLayer"
import { useTopEdge } from "@/design/dom/useTopEdge"
import { HINT, LINK, PRIMARY, SECONDARY } from "@/features/accounts/hosts/fields/styles"
import { answersSomewhere } from "@/features/accounts/hosts/places/otherAddress"
import { leadsOn, lostComputer, stayOnPhone } from "@/features/accounts/hosts/places/useAppPlace"
import { openComputer } from "@/platform/device/phoneApp"
import { shownAddress } from "@/platform/hosts/address"
import { useI18n } from "@/platform/i18n/i18n"

/** Over the page of the phone when the computer it was to show does not answer, or gives no proof that it knows this phone. It opens by itself once that is back. */
const RETRY_MS = 5000

const { t } = useI18n()
const cardEl = ref(null)
useLayer(cardEl)
useTopEdge(cardEl)
const title = computed(() => t(lostComputer.value.unpaired ? "appPlace.unpaired" : "hosts.gate.unreachable", { name: lostComputer.value.name }))
const openList = (page) => window.dispatchEvent(new CustomEvent("kt-open-host-picker", { detail: { page } }))

let timer = 0
let here = true
async function look() {
  const back = !document.hidden && !leadsOn.value && (await answersSomewhere(lostComputer.value.url))
  if (!here) return
  if (back && !leadsOn.value) openComputer(lostComputer.value)
  else timer = setTimeout(look, RETRY_MS)
}
onMounted(() => (timer = setTimeout(look, RETRY_MS)))
onBeforeUnmount(() => {
  here = false
  clearTimeout(timer)
})
</script>
