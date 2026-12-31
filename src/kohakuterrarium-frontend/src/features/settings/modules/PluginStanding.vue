<template>
  <p v-if="text" class="pb-3 -mt-1 kt-text-caption text-warm-600 dark:text-warm-300" :class="narrow ? 'px-3' : 'px-4'" data-test="standing">
    {{ text }}
    <button v-if="auth.mayChangeHost && toTurnOn && place && (holds || !module.group)" type="button" class="text-iolite hover:underline" data-action="open-settings" @click="openSettingsSection(place.section, { anchor: place.anchor })">{{ t("settings.modules.standing.open") }}</button>
  </p>
</template>

<script setup>
import { computed } from "vue"

import { machineName } from "@/state/machines/machineName"
import { useClusterStore } from "@/state/machines/cluster"
import { heldText, settingsPlace, standingText } from "@/features/settings/modules/moduleEntries"
import { openSettingsSection } from "@/state/settings/settingsNav"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"

/** What a plugin does for its creature now, and on which machine that is decided. In a group the head leads to the settings. */
const props = defineProps({
  module: { type: Object, required: true },
  home: { type: String, required: true },
  /** It stands beside tools that the plugin keeps back now. */
  holds: Boolean,
  /** It stands in the settings for every creature. */
  everyone: Boolean,
  /** A list with little room. */
  narrow: Boolean,
})

const { t } = useI18n()
const cluster = useClusterStore()
const auth = useAuthStore()

const toTurnOn = computed(() => ["closed", "missing"].includes(props.module.standing))
const place = computed(() => settingsPlace(props.module))
const text = computed(() => {
  const said = (props.holds ? heldText : standingText)(props.module, t)
  if (!said) return ""
  if (!toTurnOn.value || !cluster.showPickers) return said
  if (props.everyone) return `${said} ${t("settings.modules.standing.everyone")}`
  const machine = machineName(props.home, t)
  return `${said} ${t("settings.modules.standing.on", { machine })}`
})
</script>
