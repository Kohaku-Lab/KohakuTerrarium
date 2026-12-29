<template>
  <div :data-joined="host.id">
    <SettingsRow :title="t('joined.host', { host: host.host })" :hint="t('joined.as', { name: host.name, address: host.address })" :status="stands.text" :tone="stands.tone">
      <KButton v-if="host.state === 'parted' || (!host.runs && host.state !== 'removed')" size="sm" :disabled="busy" data-action="again" @click="$emit('again')">{{ t("joined.again") }}</KButton>
      <KButton v-if="isLost" size="sm" :aria-expanded="moving" data-control="joined.address" data-action="move" @click="moving = !moving">{{ t("joined.move") }}</KButton>
      <KButton size="sm" :disabled="busy" data-control="joined.leave" data-action="leave" @click="$emit('leave')">{{ t("joined.leave") }}</KButton>
    </SettingsRow>
    <p v-if="isLost" class="m-0 px-4 pb-3 kt-text-caption text-warm-500" data-test="new-address">{{ t("joined.lost.where", { host: host.host }) }}</p>
    <form v-if="moving && isLost" class="px-4 pb-4 flex flex-wrap items-center gap-2" @submit.prevent="$emit('move', readTyped(address).address)">
      <el-input v-model="address" size="small" class="!w-80 !max-w-full" spellcheck="false" autocomplete="off" :placeholder="t('joined.move.placeholder')" :aria-label="t('joined.move')" data-field="address" />
      <KButton size="sm" type="submit" variant="primary" :disabled="busy || !address.trim()">{{ t("joined.move.do") }}</KButton>
      <p class="m-0 basis-full kt-text-caption text-warm-500">{{ t("joined.move.hint") }}</p>
    </form>
    <SettingsRow v-if="host.login.supported && host.state !== 'removed'" :title="t('joined.login')" :hint="host.login.gone ? t('cluster.login.gone') : ''" inline>
      <el-switch size="small" :model-value="host.login.on" :disabled="busy" :aria-label="t('joined.login')" data-control="joined.login" @change="(on) => $emit('atLogin', on)" />
    </SettingsRow>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import KButton from "@/design/ActionButton.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { readTyped } from "@/features/settings/lab/joined/joined"
import { useI18n } from "@/platform/i18n/i18n"
import { useLocaleStore } from "@/platform/i18n/locale"
import { momentLabel } from "@/state/machines/useMachineTexts"

/** One KohakuTerrarium this computer works for: how the connection stands, its new address, and the way out. */
const props = defineProps({ host: { type: Object, required: true }, busy: { type: Boolean, default: false } })
defineEmits(["again", "atLogin", "leave", "move"])

const TONES = { connected: "ok", parted: "muted", removed: "warn" }

const { t } = useI18n()
const locale = useLocaleStore()
const moving = ref(false)
const address = ref("")
const isLost = computed(() => props.host.runs && ["lost", "not_yet"].includes(props.host.state))
const stands = computed(() => {
  if (!props.host.runs) return { text: t("joined.state.off"), tone: "warn" }
  const state = props.host.state || "starting"
  return { text: t(`joined.state.${state}`, { time: momentLabel(props.host.at * 1000, locale.locale) }), tone: state === "starting" ? "muted" : TONES[state] || "warn" }
})
</script>
