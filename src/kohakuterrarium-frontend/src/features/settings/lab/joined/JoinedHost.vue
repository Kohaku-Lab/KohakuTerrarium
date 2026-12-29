<template>
  <div :data-joined="host.id">
    <SettingsRow :title="t('joined.host', { host: host.host })" :hint="t('joined.as', { name: host.name, address: host.address })" :status="stands.text" :tone="stands.tone">
      <KButton v-if="host.runs && host.state === 'parted'" size="sm" :disabled="busy" data-action="again" @click="$emit('again')">{{ t("joined.again") }}</KButton>
      <KButton v-else-if="isLost" size="sm" :aria-expanded="moving" data-control="joined.address" data-action="move" @click="moving = !moving">{{ t("joined.move") }}</KButton>
      <KButton size="sm" :disabled="busy" data-control="joined.leave" data-action="leave" @click="$emit('leave')">{{ t("joined.leave") }}</KButton>
    </SettingsRow>
    <form v-if="moving && isLost" class="px-4 pb-4 flex flex-wrap items-center gap-2" @submit.prevent="$emit('move', readTyped(address).address)">
      <el-input v-model="address" size="small" class="!w-80 !max-w-full" spellcheck="false" autocomplete="off" :placeholder="t('joined.move.placeholder')" :aria-label="t('joined.move')" data-field="address" />
      <KButton size="sm" type="submit" variant="primary" :disabled="busy || !address.trim()">{{ t("joined.move.do") }}</KButton>
      <p class="m-0 basis-full kt-text-caption text-warm-500">{{ t("joined.move.hint") }}</p>
    </form>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import KButton from "@/design/ActionButton.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { readTyped } from "@/features/settings/lab/joined/joined"
import { useI18n } from "@/platform/i18n/i18n"

/** One KohakuTerrarium this computer works for: how the connection stands, its new address, and the way out. */
const props = defineProps({ host: { type: Object, required: true }, busy: { type: Boolean, default: false } })
defineEmits(["again", "leave", "move"])

const TONES = { connected: "ok", parted: "muted", removed: "warn" }

const { t } = useI18n()
const moving = ref(false)
const address = ref("")
const isLost = computed(() => !props.host.runs || !["connected", "removed"].includes(props.host.state))
const stands = computed(() => {
  if (!props.host.runs) return { text: t("joined.state.off"), tone: "warn" }
  const state = props.host.state || "starting"
  return { text: t(`joined.state.${state}`), tone: state === "starting" ? "muted" : TONES[state] || "warn" }
})
</script>
