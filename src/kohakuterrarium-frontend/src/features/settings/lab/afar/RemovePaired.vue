<template>
  <KButton size="sm" :disabled="remote.busy" :aria-label="t('remote.device.removeNamed', { name: machine.name })" :data-control="`afar.remove:${machine.name}`" data-action="remove" :data-machine="machine.id" @click="$emit('remove', machine)">{{ t("common.remove") }}</KButton>
</template>

<script setup>
import KButton from "@/design/ActionButton.vue"
import { useI18n } from "@/platform/i18n/i18n"
import { useRemoteAccessStore } from "@/state/remote/remoteAccess"

/** The button that shuts one paired computer out for good. */
defineProps({ machine: { type: Object, required: true } })
defineEmits(["remove"])

const { t } = useI18n()
const remote = useRemoteAccessStore()
</script>
