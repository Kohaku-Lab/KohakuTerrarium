<template>
  <SetupScreen v-if="showsSetup(setup.view)" class="m-auto px-4 py-6" />
  <div v-else-if="ready" class="m-auto w-full px-4 flex flex-col items-center gap-6">
    <div v-if="setup.view?.beginning || justConnected" class="w-full max-w-[36rem] flex flex-col gap-4">
      <p v-if="justConnected" role="status" class="m-0 flex items-start gap-2 kt-text-body text-warm-700 dark:text-warm-200" data-control="setup.done" data-test="lab-connected"><span class="i-carbon-checkmark-filled text-sage mt-0.5 shrink-0" />{{ justConnected }}</p>
      <BeginOffer v-if="setup.view?.beginning" @new="$emit('new', $event)" />
    </div>
    <LabEmptyHero v-if="!setup.view?.beginning" :starts="starts" @new="$emit('new', $event)">
      <template v-if="offers" #default
        ><button type="button" class="mt-1.5 min-h-11 sm:min-h-8 px-3 rounded-lg kt-text-body font-medium border-none bg-iolite text-white hover:bg-iolite-shadow" data-test="lab-setup" @click="connectModel">{{ t("setup.connect") }}</button></template
      >
    </LabEmptyHero>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, watch } from "vue"

import LabEmptyHero from "@/features/lab/shared/LabEmptyHero.vue"
import { kept, loadKept } from "@/features/pointing/lessons/kept"
import { lacksModel, showsSetup } from "@/features/setup/way"
import { connectModel, justConnected, loadSetup, setup, wasFine } from "@/state/setup/state"
import { useHostsStore } from "@/platform/hosts/hosts"
import { useI18n } from "@/platform/i18n/i18n"
import { lazyView } from "@/platform/pageVersion/lazyView"

const BeginOffer = lazyView(() => import("@/features/setup/offers/BeginOffer.vue"), { prefetch: false })
const SetupScreen = lazyView(() => import("@/features/setup/screen/SetupScreen.vue"), { prefetch: false })

/** The lab with nothing running: setup until this host is ready and somebody new chose what they want and, on a phone, where KT runs, then the question how to begin until it is closed, then the start button and the quick starts. */
defineProps({ starts: { type: Array, default: () => [] } })
defineEmits(["new"])

const { t } = useI18n()
const fine = wasFine()
const ready = computed(() => (setup.view && kept.loaded) || setup.failed || fine)
const offers = computed(() => lacksModel(setup.view))

onBeforeUnmount(() => (justConnected.value = ""))
watch(
  () => useHostsStore().activeHostId,
  (_, before) => {
    if (before !== undefined) setup.view = null
    void loadSetup()
    void loadKept()
  },
  { immediate: true },
)
</script>
