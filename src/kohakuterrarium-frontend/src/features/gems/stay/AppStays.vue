<template>
  <span v-if="!stays" :class="HINT">{{ t("gems.tell.whereHint") }}</span>
  <template v-else>
    <span :class="HINT" data-test="gem-app-stays">{{ t("gems.stay.tray") }}</span>
    <label v-if="offers && startsAlone === false" class="kt-v2-card mt-1 min-h-11 px-3 py-1.5 flex items-center gap-2.5 cursor-pointer">
      <span class="i-carbon-power shrink-0 text-warm-500" />
      <span class="flex-1 min-w-0">
        <span class="block kt-text-body text-warm-800 dark:text-warm-100">{{ t("gems.stay.withComputer") }}</span>
        <span class="block" :class="HINT">{{ t("gems.stay.withComputerHint") }}</span>
      </span>
      <el-switch v-model="wanted" data-test="gem-with-computer" />
    </label>
  </template>
</template>

<script setup>
import { computed, onMounted, ref } from "vue"

import { HINT } from "@/features/gems/setup/words"
import { getAutostart } from "@/platform/desktop/hostBridge"
import { useShellSettings } from "@/platform/desktop/useShellSettings"
import { useHostsStore } from "@/platform/hosts/hosts"
import { useI18n } from "@/platform/i18n/i18n"

/** Whether KT goes on when its window closes, and, for a new Gem, the offer to start it with the computer. */
defineProps({ offers: { type: Boolean, default: false } })
const wanted = defineModel({ type: Boolean, default: false })

const { t } = useI18n()
const hosts = useHostsStore()
const { settings } = useShellSettings()
const stays = computed(() => !hosts.activeHostId && settings.value?.gemLives !== undefined)
// `null` until the app has said it, and where it cannot.
const startsAlone = ref(null)
onMounted(async () => (startsAlone.value = await getAutostart()))
</script>
