<template>
  <SettingsGroup data-place="pairing" :title="t('remote.pair.title')">
    <div class="p-4 flex gap-5 tight:flex-col tight:items-center" data-test="remote-pairing">
      <!-- A scanner needs dark on light, in the dark theme too. -->
      <svg v-if="code" :viewBox="`0 0 ${code.qr.size} ${code.qr.size}`" class="w-56 h-56 p-3 shrink-0 rounded-lg bg-white" role="img" :aria-label="t('remote.pair.qr')" shape-rendering="crispEdges" data-control="pair.code" data-qr>
        <path :d="code.qr.path" fill="#000" />
      </svg>
      <div class="flex-1 min-w-0 flex flex-col gap-3 tight:w-full">
        <template v-if="code">
          <ol class="list-decimal pl-5 flex flex-col gap-1 kt-text-body text-warm-700 dark:text-warm-200">
            <li>{{ t("remote.pair.scan") }}</li>
            <li>{{ t(remote.self.at_computer ? "remote.pair.compare" : "remote.pair.compareThere") }}</li>
          </ol>
          <div>
            <p class="kt-text-body text-warm-700 dark:text-warm-200">{{ t("remote.pair.type") }}</p>
            <p class="mt-1 font-mono text-3xl tracking-widest select-all text-warm-800 dark:text-warm-100" data-code>{{ code.text }}</p>
          </div>
          <div class="kt-text-caption text-warm-500">
            <p>{{ t("remote.pair.link") }}</p>
            <p class="mt-0.5 font-mono break-all select-all text-warm-700 dark:text-warm-200" data-link>{{ code.link }}</p>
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
import { computed } from "vue"

import KButton from "@/design/ActionButton.vue"
import { useSecondsLeft } from "@/features/settings/remote/useSecondsLeft"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import { useRemoteAccessStore } from "@/features/settings/remote/remoteAccess"
import { useI18n } from "@/platform/i18n/i18n"

/** The code one more device scans, or the button that shows it. */
const { t } = useI18n()
const remote = useRemoteAccessStore()

const code = computed(() => remote.status.code)
const waiting = computed(() => (remote.status.request?.page ? null : remote.status.request))
/** A device waits for its answer, which only somebody at the computer can give. */
const waitsThere = computed(() => waiting.value && !remote.self.at_computer)
/** The same at the computer, once the question was put off. */
const asks = computed(() => (remote.self.at_computer ? waiting.value : null))
const left = useSecondsLeft((status) => (status?.code ?? status?.request)?.seconds_left)
const time = computed(() => `${Math.floor((left.value || 0) / 60)}:${String((left.value || 0) % 60).padStart(2, "0")}`)
</script>
