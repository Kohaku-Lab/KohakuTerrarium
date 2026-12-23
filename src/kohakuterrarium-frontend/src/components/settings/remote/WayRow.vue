<template>
  <SettingsRow :title="t(`remote.way.${way.id}`)" :hint="t(`remote.way.${way.id}.hint`)" :status="note" :tone="tone" :data-way="way.id">
    <template v-if="way.experimental" #detail>
      <span class="chip-amber mt-1 inline-block" data-experimental>{{ t("remote.experimental") }}</span>
    </template>
    <KButton v-if="active" size="sm" :disabled="remote.busy" data-action="close" @click="remote.close()">{{ t("remote.close") }}</KButton>
    <KButton v-else size="sm" :variant="other ? 'secondary' : 'primary'" :disabled="remote.busy || Boolean(way.missing)" data-action="open" @click="remote.open(way.id)">{{ t("remote.open") }}</KButton>
  </SettingsRow>
</template>

<script setup>
import { computed } from "vue"

import KButton from "@/components/common/ActionButton.vue"
import SettingsRow from "@/components/settings/ui/SettingsRow.vue"
import { useRemoteAccessStore } from "@/stores/remoteAccess"
import { useI18n } from "@/utils/i18n"

/** One way other devices can reach this computer, with its switch and what became of it. */
const props = defineProps({ way: { type: Object, required: true } })

const { t } = useI18n()
const remote = useRemoteAccessStore()

const mine = computed(() => remote.status.way === props.way.id)
const active = computed(() => mine.value && remote.status.state !== "closed")
const other = computed(() => remote.status.state !== "closed")

const note = computed(() => {
  if (active.value) return t(`remote.state.${remote.status.state}`)
  if (mine.value && remote.status.reason) return t(`remote.reason.${remote.status.reason}`)
  return props.way.missing ? t(`remote.reason.${props.way.missing}`) : ""
})
const tone = computed(() => {
  if (active.value) return remote.status.state === "open" ? "ok" : "muted"
  return remote.status.reason === "not_protected" ? "error" : "warn"
})
</script>
