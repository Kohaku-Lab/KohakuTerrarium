<template>
  <SetupScreen v-if="unfinished(setup.view)" class="m-auto px-4 py-6" />
  <div v-else-if="ready" class="m-auto flex flex-col items-center">
    <LabEmptyHero :starts="starts" @new="$emit('new', $event)">
      <template v-if="offers" #default
        ><button type="button" class="mt-1.5 min-h-11 sm:min-h-8 px-3 rounded-lg text-xs font-medium border-none bg-iolite text-white hover:bg-iolite-shadow" data-test="lab-setup" @click="connectModel">{{ t("setup.connect") }}</button></template
      >
    </LabEmptyHero>
  </div>
</template>

<script setup>
import { computed, watch } from "vue"

import LabEmptyHero from "@/features/lab/shared/LabEmptyHero.vue"
import { connectModel, loadSetup, setup, unfinished, wasFine } from "@/features/setup/state"
import { followBrowserLanguage } from "@/features/setup/browserLanguage"
import { useHostsStore } from "@/platform/hosts/hosts"
import { useI18n } from "@/platform/i18n/i18n"
import { lazyView } from "@/platform/pageVersion/lazyView"

const SetupScreen = lazyView(() => import("@/features/setup/screen/SetupScreen.vue"), { prefetch: false })

/** The lab with nothing running: setup until this host is ready, then the start button and the quick starts. */
defineProps({ starts: { type: Array, default: () => [] } })
defineEmits(["new"])

const { t } = useI18n()
const fine = wasFine()
const ready = computed(() => setup.view || setup.failed || fine)
const offers = computed(() => setup.view?.audience === "owner" && !setup.view.connected)

/** The first run speaks the language of the browser, unless one was chosen here. */
async function ask() {
  await loadSetup()
  if (unfinished(setup.view) && (await followBrowserLanguage())) await loadSetup()
}
watch(
  () => useHostsStore().activeHostId,
  (_, before) => {
    if (before !== undefined) setup.view = null
    void ask()
  },
  { immediate: true },
)
</script>
