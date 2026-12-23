<template>
  <SettingsRow :title="name" :hint="used" :status="device.unused ? t('remote.device.unused') : ''" tone="warn" :data-device="device.id" inline>
    <KButton size="sm" :disabled="remote.busy" :aria-label="t('remote.device.removeNamed', { name })" :data-control="`device.remove:${name}`" data-action="remove" @click="remote.removeDevice(device.id)">{{ t("common.remove") }}</KButton>
  </SettingsRow>
</template>

<script setup>
import { computed } from "vue"

import KButton from "@/design/ActionButton.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { useLocaleStore } from "@/platform/i18n/locale"
import { useRemoteAccessStore } from "@/features/settings/remote/remoteAccess"
import { useI18n } from "@/platform/i18n/i18n"
import { relativeTime } from "@/platform/time/relativeTime"

/** A paired device or page: when it was here last, and the way to shut it out. */
const props = defineProps({ device: { type: Object, required: true } })

const { t } = useI18n()
const locale = useLocaleStore()
const remote = useRemoteAccessStore()

const browser = computed(() => props.device.name || t("remote.device.unknown"))
const name = computed(() => (props.device.page ? `${props.device.page} (${browser.value})` : browser.value))
const used = computed(() => (props.device.connected ? t("remote.device.connected") : t("remote.device.used", { time: relativeTime(props.device.used_at * 1000, locale.locale) })))
</script>
