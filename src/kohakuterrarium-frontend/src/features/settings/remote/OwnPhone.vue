<template>
  <SettingsGroup data-place="own-phone" :title="t('ownPhone.title')">
    <div class="p-4 flex gap-5 tight:flex-col tight:items-center" data-test="own-phone">
      <template v-if="mine?.request">
        <div class="flex-1 min-w-0 flex flex-col gap-3" data-waiting>
          <p class="kt-text-body text-warm-700 dark:text-warm-200">{{ t("remote.ask.title", { name: mine.request.device || t("remote.device.unknown") }) }}</p>
          <p class="kt-text-body text-warm-600 dark:text-warm-300">{{ t("remote.ask.compare") }}</p>
          <p class="font-mono text-4xl tracking-[0.3em] font-semibold text-[var(--kg-ink-amber)]" data-number>{{ mine.request.number }}</p>
          <div class="flex flex-wrap gap-2">
            <KButton :disabled="busy" data-action="refuse" @click="act(() => api.answer(mine.request.id, false))">{{ t("remote.ask.refuse") }}</KButton>
            <KButton variant="primary" :disabled="busy" data-action="allow" @click="act(() => api.answer(mine.request.id, true))">{{ t("remote.ask.allow") }}</KButton>
          </div>
        </div>
      </template>
      <template v-else-if="mine?.code">
        <QrPicture :qr="link.qr" :label="t('remote.pair.qr')" />
        <div class="flex-1 min-w-0 flex flex-col gap-3 tight:w-full">
          <AddressChoice v-model="way" :ways="links.map((one) => one.way)" />
          <ol class="list-decimal pl-5 flex flex-col gap-1 kt-text-body text-warm-700 dark:text-warm-200">
            <li>{{ t("ownPhone.scan") }}</li>
            <li>{{ t("ownPhone.compare") }}</li>
            <li>{{ t("ownPhone.login") }}</li>
          </ol>
          <div>
            <p class="kt-text-body text-warm-700 dark:text-warm-200">{{ t("remote.pair.type") }}</p>
            <p class="mt-1 font-mono text-3xl tracking-widest select-all text-warm-800 dark:text-warm-100" data-code>{{ mine.code.text }}</p>
          </div>
          <div class="kt-text-caption text-warm-500">
            <p>{{ t("remote.pair.link") }}</p>
            <p class="mt-0.5 font-mono break-all select-all text-warm-700 dark:text-warm-200" data-link>{{ link.link }}</p>
          </div>
          <p class="kt-text-caption text-warm-500">{{ t("remote.pair.left", { time }) }}</p>
        </div>
      </template>
      <div v-else-if="mine?.address" class="flex-1 min-w-0 flex flex-col gap-3">
        <p v-if="mine.code_voided" class="kt-text-body text-[var(--kg-ink-coral)]" role="alert">{{ t("remote.pair.voided") }}</p>
        <p v-else class="kt-text-body text-warm-600 dark:text-warm-300">{{ t("ownPhone.open") }}</p>
        <div>
          <KButton variant="primary" :disabled="busy" data-action="code" @click="act(() => api.newCode(page))">{{ t("remote.pair.show") }}</KButton>
        </div>
      </div>
      <template v-else-if="mine?.here">
        <QrPicture :qr="mine.here.qr" :label="t('remote.pair.qr')" />
        <div class="flex-1 min-w-0 flex flex-col gap-3 tight:w-full">
          <p class="kt-text-body text-warm-700 dark:text-warm-200">{{ t("ownPhone.here") }}</p>
          <div class="kt-text-caption text-warm-500">
            <p>{{ t("ownPhone.address") }}</p>
            <p class="mt-0.5 font-mono break-all select-all text-warm-700 dark:text-warm-200" data-link>{{ mine.here.link }}</p>
          </div>
        </div>
      </template>
      <p v-else-if="mine" class="kt-text-body text-warm-600 dark:text-warm-300" data-closed>{{ withContact(t("ownPhone.closed")) }}</p>
      <p v-else class="kt-text-caption text-warm-500">{{ error || t("common.loading") }}</p>
    </div>
    <p v-if="mine && error" class="px-4 py-2 kt-text-caption text-[var(--kg-ink-coral)]" role="alert">{{ error }}</p>
  </SettingsGroup>
  <SettingsGroup v-if="mine?.devices.length" data-place="own-phones" :title="t('ownPhone.devices')">
    <DeviceRow v-for="device in mine.devices" :key="device.id" :device="device" :busy="busy" @remove="act(() => api.removeDevice(device.id))" />
  </SettingsGroup>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from "vue"

import KButton from "@/design/ActionButton.vue"
import QrPicture from "@/design/QrPicture.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import AddressChoice from "@/features/settings/remote/AddressChoice.vue"
import DeviceRow from "@/features/settings/remote/DeviceRow.vue"
import { ownPhoneAPI as api } from "@/state/remote/api"
import { linksOf } from "@/state/remote/openings"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { reasonOf } from "@/platform/api/refusals"
import { withContact } from "@/platform/hosts/contact"
import { useHostsStore } from "@/platform/hosts/hosts"
import { useI18n } from "@/platform/i18n/i18n"
import { useNow } from "@/platform/time/useNow"
import { createVisibilityInterval } from "@/platform/time/useVisibilityInterval"

/** The way in for the phone of somebody who does not run this KT, asked for only while it is shown. */
const POLL_MS = 3000

const { t } = useI18n()
const mine = ref(null)
const error = ref("")
const busy = ref(false)
const links = computed(() => linksOf(mine.value?.code))
const way = ref("")
const link = computed(() => links.value.find((one) => one.way === way.value) || links.value[0])
const page = useHostsStore().loginHost.url || window.location.origin

const now = useNow(1000)
const readAt = ref(0)
const time = computed(() => {
  const left = Math.max(0, Math.ceil(mine.value.code.seconds_left - Math.max(0, now.value - readAt.value) / 1000))
  return `${Math.floor(left / 60)}:${String(left % 60).padStart(2, "0")}`
})

let asked = 0
async function refresh() {
  const own = ++asked
  try {
    const next = await api.status(page)
    if (own !== asked) return
    if (!mine.value) error.value = ""
    mine.value = next
    readAt.value = Date.now()
  } catch (err) {
    if (own === asked && !mine.value) error.value = apiErrorDetail(err)
  }
}

async function act(call) {
  busy.value = true
  error.value = ""
  try {
    await call()
  } catch (err) {
    error.value = reasonOf(err) || apiErrorDetail(err)
  }
  await refresh()
  busy.value = false
}

const poller = createVisibilityInterval(refresh, POLL_MS, { immediate: true })
onMounted(() => poller.start())
onBeforeUnmount(() => poller.stop())
</script>
