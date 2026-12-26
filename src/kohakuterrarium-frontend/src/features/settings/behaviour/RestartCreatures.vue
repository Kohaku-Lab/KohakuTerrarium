<template>
  <SettingsGroup v-if="mayRestart" data-place="restart-creatures">
    <SettingsRow :title="t('settings.node.restart')" :hint="hint" :status="leftOut && t('node.leftOut', { names: leftOut })" tone="warn">
      <KButton size="sm" :disabled="node.asking" data-test="node-restart" @click="restart">{{ t("behaviour.restart") }}</KButton>
    </SettingsRow>
  </SettingsGroup>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from "vue"
import { ElMessage } from "element-plus"

import KButton from "@/design/ActionButton.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { lossText } from "@/state/machines/lossText"
import { useNodeProcessStore } from "@/state/machines/nodeProcess"
import { useAuthStore } from "@/platform/hosts/auth"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"

/** Restarts all creatures, and says what that ends at this moment. */
const LOOK_MS = 5000

const { t, locale } = useI18n()
const auth = useAuthStore()
const node = useNodeProcessStore()
// Those of all accounts run in the server together, if they do.
const mayRestart = computed(() => node.isSeparate || auth.mayChangeHost)
const losses = ref(null)
const hint = computed(() => {
  const said = [t("settings.node.restartHint")]
  const ends = lossText(t, losses.value, locale.value)
  if (losses.value) said.push(ends ? t("settings.node.restartEnds", { losses: ends }) : t("settings.node.restartFree"))
  return said.join(/^(zh|ja)/.test(locale.value) ? "" : " ")
})
const leftOut = computed(() => (node.status.left_out || []).join(", "))

async function look() {
  if (document.hidden) return
  try {
    losses.value = await node.losses()
  } catch {
    losses.value = null
  }
}

let looking = null
onMounted(() => {
  look()
  looking = setInterval(look, LOOK_MS)
})
onBeforeUnmount(() => clearInterval(looking))

async function restart() {
  try {
    await node.restart()
    ElMessage.success(t("settings.node.restarted"))
  } catch (err) {
    ElMessage.error(apiErrorDetail(err))
  }
}
</script>
