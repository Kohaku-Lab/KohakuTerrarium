<template>
  <div :data-ssh="server.name">
    <SettingsRow :title="server.name" :hint="server.text === server.name ? '' : signsShown(server.text)" :status="stands.text" :tone="stands.tone">
      <template #detail>
        <p v-if="where" class="m-0 mt-0.5 kt-text-caption text-warm-500 break-words" data-test="ssh-there">{{ where }}</p>
      </template>
      <span v-if="server.state === 'working'" class="i-carbon-circle-dash animate-spin text-warm-500" aria-hidden="true" />
      <KButton v-if="['again', 'stopped'].includes(server.state) && !server.reason?.key" size="sm" :disabled="store.busy" :data-control="`ssh.again:${server.name}`" @click="store.again(server.id)">{{ t("bySsh.again") }}</KButton>
      <KButton size="sm" :disabled="store.busy" :aria-label="t('remote.device.removeNamed', { name: server.name })" :data-control="`ssh.remove:${server.name}`" @click="$emit('remove')">{{ t("common.remove") }}</KButton>
    </SettingsRow>
    <div v-if="server.reason" class="px-4 pb-3" role="alert" data-test="ssh-why">
      <template v-if="isOwn(server.reason)">
        <p class="m-0 flex items-start gap-1.5 kt-text-body text-coral-shadow dark:text-coral-light">
          <span class="i-carbon-warning mt-0.5 shrink-0" /><span class="min-w-0 break-words">{{ sentenceOf(server.reason, t) }}</span>
        </p>
        <code v-if="server.reason.detail" class="block mt-1.5 font-mono kt-text-code whitespace-pre-wrap break-words text-warm-500">{{ signsShown(server.reason.detail) }}</code>
        <CommandLine v-if="server.reason.do" class="mt-2" :command="server.reason.do" />
      </template>
      <PlaceCheck v-else :told="told" :busy="store.busy" @know="know" />
      <p v-if="error" class="m-0 mt-1 kt-text-caption text-coral-shadow dark:text-coral-light">{{ error }}</p>
    </div>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import KButton from "@/design/ActionButton.vue"
import { signsShown } from "@/design/format/signs"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { isOwn, refusedText, sentenceOf } from "@/features/settings/lab/ssh/reasons"
import { useSshServersStore } from "@/features/settings/lab/ssh/servers"
import CommandLine from "@/features/accounts/hosts/fields/CommandLine.vue"
import PlaceCheck from "@/features/worksAt/PlaceCheck.vue"
import { useI18n } from "@/platform/i18n/i18n"

/** One server: what KT does there now or what is in the way, where KT lies there, and the way out. */
const props = defineProps({ server: { type: Object, required: true } })
defineEmits(["remove"])

const TONES = { connected: "ok", again: "warn" }

const { t } = useI18n()
const store = useSshServersStore()
const error = ref("")

const stands = computed(() => {
  const { state, step } = props.server
  if (state === "working") {
    const facts = Object.fromEntries(Object.entries(step).map(([name, value]) => [name, signsShown(String(value))]))
    return { text: t(`bySsh.step.${step.name}`, facts).trim(), tone: "muted" }
  }
  // Nothing works yet at a server that never was a machine.
  if (state === "again" && !props.server.pairing) return { text: t("bySsh.state.again.new"), tone: "warn" }
  // What it waits for stands below.
  if (state === "stopped") return { text: "", tone: "muted" }
  return { text: t(`bySsh.state.${state}`), tone: TONES[state] || "muted" }
})
/** What KT put there, or whose KT it uses. */
const where = computed(() => {
  const there = props.server.there
  if (!there.folder) return ""
  const facts = { folder: signsShown(there.folder), command: signsShown(there.command || ""), megabytes: there.megabytes }
  return t(there.command ? "bySsh.there.theirs" : "bySsh.there.own", facts)
})
const told = computed(() => ({
  ok: false,
  reason: { host: props.server.text, ...props.server.reason },
  place: { label: props.server.text },
}))

async function know(key) {
  error.value = ""
  try {
    await store.knowHost(props.server.id, key)
  } catch (err) {
    error.value = refusedText(err, t)
  }
}
</script>
