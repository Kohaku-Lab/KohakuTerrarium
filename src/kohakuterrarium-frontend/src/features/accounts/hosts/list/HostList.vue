<template>
  <div class="flex flex-col gap-3">
    <ul class="m-0 p-0 list-none flex flex-col gap-2">
      <HostRow v-for="host in all" :key="host.id || ''" :host="host" :answer="host.answer || answers[host.id || '']" :active="host.id === hosts.activeHostId" @use="$emit('use', host)" @edit="$emit('edit', host)" />
    </ul>
    <button type="button" :class="[SECONDARY, 'self-start']" data-test="hosts-add" data-control="place.add" @click="$emit('add')"><span class="i-carbon-add" />{{ t(!app ? "hosts.add.title" : all.length > 1 ? "appPlace.another" : "appPlace.computer") }}</button>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { SECONDARY } from "@/features/accounts/hosts/fields/styles"
import HostRow from "@/features/accounts/hosts/list/HostRow.vue"
import { phoneHost } from "@/features/accounts/hosts/places/phoneHost"
import { inPhoneApp, onThisPhone } from "@/platform/device/phoneApp"
import { useHostsStore } from "@/platform/hosts/hosts"
import { useI18n } from "@/platform/i18n/i18n"

/** The servers of this device; in the app of a phone, on the page of a computer, the phone itself stands among them. */
defineProps({ answers: { type: Object, required: true } })
defineEmits(["use", "edit", "add"])

const { t } = useI18n()
const hosts = useHostsStore()
const app = inPhoneApp()
const phone = app && !onThisPhone() ? [phoneHost()] : []
const all = computed(() => [hosts.pageHost, ...phone, ...hosts.hosts])
</script>
