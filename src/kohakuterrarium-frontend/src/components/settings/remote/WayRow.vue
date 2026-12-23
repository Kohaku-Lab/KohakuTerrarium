<template>
  <SettingsRow :title="t(`remote.way.${way.id}`)" :hint="t(`remote.way.${way.id}.hint`)" :status="note" :tone="tone" :data-way="way.id">
    <template v-if="way.experimental" #detail>
      <span class="chip-amber mt-1 inline-block" data-experimental>{{ t("remote.experimental") }}</span>
    </template>
    <KButton v-if="active" size="sm" :disabled="remote.busy" data-action="close" @click="remote.close()">{{ t("remote.close") }}</KButton>
    <KButton v-else-if="way.download" size="sm" :disabled="remote.busy || downloading" data-action="download" @click="download">{{ t("remote.download") }}</KButton>
    <KButton v-else size="sm" :variant="other ? 'secondary' : 'primary'" :disabled="remote.busy || Boolean(way.missing)" data-action="open" @click="remote.open(way.id)">{{ t("remote.open") }}</KButton>
  </SettingsRow>
</template>

<script setup>
import { computed } from "vue"
import { ElMessageBox } from "element-plus"

import KButton from "@/components/common/ActionButton.vue"
import SettingsRow from "@/components/settings/ui/SettingsRow.vue"
import { useRemoteAccessStore } from "@/stores/remoteAccess"
import { useI18n } from "@/utils/i18n"

/** One way other devices can reach this computer: its program, its switch, what became of it. */
const props = defineProps({ way: { type: Object, required: true } })

const ALARMING = ["not_protected", "fingerprint_wrong"]

const { t } = useI18n()
const remote = useRemoteAccessStore()

const mine = computed(() => remote.status.way === props.way.id)
const active = computed(() => mine.value && remote.status.state !== "closed")
const other = computed(() => remote.status.state !== "closed")
const downloading = computed(() => typeof props.way.download?.done === "number")
const megabytes = (bytes) => Math.round(bytes / 1e6)

const reason = computed(() => props.way.download?.reason || (mine.value && remote.status.reason) || props.way.missing)
const note = computed(() => {
  if (active.value) return t(`remote.state.${remote.status.state}`)
  if (downloading.value) return t("remote.download.progress", { done: megabytes(props.way.download.done), size: megabytes(props.way.download.size) })
  return reason.value ? t(`remote.reason.${reason.value}`) : ""
})
const tone = computed(() => {
  if (active.value) return remote.status.state === "open" ? "ok" : "muted"
  if (downloading.value || reason.value === "program_missing") return "muted"
  return ALARMING.includes(reason.value) ? "error" : "warn"
})

async function download() {
  const { name, source, size } = props.way.download
  try {
    await ElMessageBox.confirm(t("remote.download.confirm", { name, source, size: megabytes(size) }), t("remote.download.title"), { confirmButtonText: t("remote.download"), cancelButtonText: t("common.cancel") })
  } catch {
    return
  }
  await remote.download(props.way.id)
}
</script>
