<template>
  <p v-if="text" class="px-3 pb-3 -mt-1 kt-text-caption text-warm-600 dark:text-warm-300" data-test="standing">
    {{ text }}
    <button v-if="auth.mayChangeHost && toTurnOn" type="button" class="text-iolite hover:underline" data-action="open-settings" @click="openSettingsSection('computer', { anchor: ANCHORS[name] })">{{ t("settings.modules.standing.open") }}</button>
  </p>
</template>

<script setup>
import { computed } from "vue"

import { machineName } from "@/features/cluster/machineName"
import { useClusterStore } from "@/features/cluster/store/cluster"
import { openSettingsSection } from "@/features/settings/store/settingsNav"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"

/** What a plugin does for its creature now, and on which machine that is decided. */
const props = defineProps({
  name: { type: String, required: true },
  standing: { type: String, required: true },
  home: { type: String, required: true },
})

const ANCHORS = { browser: "computer-browser", computer: "computer-places" }

const { t } = useI18n()
const cluster = useClusterStore()
const auth = useAuthStore()

const toTurnOn = computed(() => ["closed", "missing"].includes(props.standing))
const text = computed(() => {
  const key = `settings.modules.standing.${props.name}.${props.standing}`
  const said = t(key)
  if (said === key) return ""
  if (!toTurnOn.value || !cluster.showPickers) return said
  const machine = machineName(props.home, t)
  return `${said} ${t("settings.modules.standing.on", { machine })}`
})
</script>
