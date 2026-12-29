<template>
  <SettingsGroup data-place="pairing" :title="t('remote.pair.title')">
    <div class="p-4 flex gap-5 tight:flex-col tight:items-center" data-test="remote-pairing">
      <QrPicture v-if="code" :qr="link.qr" :label="t('remote.pair.qr')" data-control="pair.code" />
      <div class="flex-1 min-w-0 flex flex-col gap-3 tight:w-full">
        <template v-if="code">
          <AddressChoice v-model="way" :ways="links.map((one) => one.way)" />
          <ol class="list-decimal pl-5 flex flex-col gap-1 kt-text-body text-warm-700 dark:text-warm-200">
            <li>{{ t("remote.pair.scan") }}</li>
            <li>{{ t(remote.mayAnswer ? "remote.pair.compare" : "remote.pair.compareThere") }}</li>
          </ol>
          <div>
            <p class="kt-text-body text-warm-700 dark:text-warm-200">{{ t("remote.pair.type") }}</p>
            <p class="mt-1 font-mono text-3xl tracking-widest select-all text-warm-800 dark:text-warm-100" data-code>{{ code.text }}</p>
          </div>
          <div class="kt-text-caption text-warm-500">
            <p>{{ t("remote.pair.link") }}</p>
            <p class="mt-0.5 font-mono break-all select-all text-warm-700 dark:text-warm-200" data-link>{{ link.link }}</p>
          </div>
          <p class="kt-text-caption text-warm-500" data-left>{{ t("remote.pair.left", { time }) }}</p>
        </template>
        <p v-else-if="waitsThere" class="kt-text-body text-warm-600 dark:text-warm-300" data-waits-there>{{ t("remote.pair.compareThere") }}</p>
        <template v-else-if="asks">
          <p class="kt-text-body text-warm-600 dark:text-warm-300">{{ t("remote.ask.waits", { name: asks.device || t("remote.device.unknown") }) }}</p>
          <div>
            <KButton variant="primary" data-action="answer" @click="remote.postpone(null)">{{ t("remote.ask.answer") }}</KButton>
          </div>
        </template>
        <template v-else>
          <p v-if="remote.status.code_voided" class="kt-text-body text-[var(--kg-ink-coral)]" role="alert">{{ t("remote.pair.voided") }}</p>
          <p v-else class="kt-text-body text-warm-600 dark:text-warm-300">{{ t("remote.pair.another") }}</p>
          <div>
            <KButton variant="primary" :disabled="remote.busy" data-control="pair.show" data-action="code" @click="remote.newCode()">{{ t("remote.pair.show") }}</KButton>
          </div>
        </template>
      </div>
    </div>
  </SettingsGroup>
</template>

<script setup>
import { computed, ref } from "vue"

import KButton from "@/design/ActionButton.vue"
import QrPicture from "@/design/QrPicture.vue"
import AddressChoice from "@/features/settings/remote/AddressChoice.vue"
import { useSecondsLeft } from "@/features/settings/remote/useSecondsLeft"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import { linksOf } from "@/state/remote/openings"
import { useRemoteAccessStore } from "@/state/remote/remoteAccess"
import { useI18n } from "@/platform/i18n/i18n"

/** The code one more device scans, good at every open address, or the button that shows it. */
const { t } = useI18n()
const remote = useRemoteAccessStore()

const code = computed(() => remote.status.code)
const links = computed(() => linksOf(code.value))
const way = ref("")
const link = computed(() => links.value.find((one) => one.way === way.value) || links.value[0])
const waiting = computed(() => (remote.status.request?.page || remote.status.request?.machine ? null : remote.status.request))
/** A device waits for its answer, which this page cannot give. */
const waitsThere = computed(() => waiting.value && !remote.mayAnswer)
/** The same where this page can, once the question was put off. */
const asks = computed(() => (remote.mayAnswer ? waiting.value : null))
const left = useSecondsLeft((status) => (status?.code ?? status?.request)?.seconds_left)
const time = computed(() => `${Math.floor((left.value || 0) / 60)}:${String((left.value || 0) % 60).padStart(2, "0")}`)
</script>
