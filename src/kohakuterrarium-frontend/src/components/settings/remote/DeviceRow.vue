<template>
  <SettingsRow :title="name" :hint="used" :status="device.unused ? t('remote.device.unused') : ''" tone="warn" :data-device="device.id" inline>
    <KButton size="sm" :disabled="remote.busy" :aria-label="t('remote.device.removeNamed', { name })" data-action="remove" @click="remove">{{ t("common.remove") }}</KButton>
  </SettingsRow>
</template>

<script setup>
import { computed } from "vue"
import { ElMessageBox } from "element-plus"

import KButton from "@/components/common/ActionButton.vue"
import SettingsRow from "@/components/settings/ui/SettingsRow.vue"
import { useLocaleStore } from "@/stores/locale"
import { useRemoteAccessStore } from "@/stores/remoteAccess"
import { useI18n } from "@/utils/i18n"
import { relativeTime } from "@/utils/relativeTime"

/** A paired device or page: when it was here last, and the way to shut it out. */
const props = defineProps({ device: { type: Object, required: true } })

const { t } = useI18n()
const locale = useLocaleStore()
const remote = useRemoteAccessStore()

const browser = computed(() => props.device.name || t("remote.device.unknown"))
const name = computed(() => (props.device.page ? `${props.device.page} (${browser.value})` : browser.value))
const used = computed(() => (props.device.connected ? t("remote.device.connected") : t("remote.device.used", { time: relativeTime(props.device.used_at * 1000, locale.locale) })))

async function remove() {
  try {
    await ElMessageBox.confirm(t("remote.device.removeConfirm"), t("remote.device.removeTitle"), { type: "warning", confirmButtonText: t("common.remove"), cancelButtonText: t("common.cancel") })
  } catch {
    return
  }
  await remote.removeDevice(props.device.id)
}
</script>
