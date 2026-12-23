<template>
  <SettingsGroup data-place="other-pages" v-if="pages?.offered" :title="t('remote.pages.title')" :description="t('remote.pages.hint')" data-test="remote-pages">
    <SettingsRow v-if="asks" :title="t('remote.ask.waits', { name: asks.page })">
      <KButton size="sm" variant="primary" data-action="answer-page" @click="remote.postpone(null)">{{ t("remote.ask.answer") }}</KButton>
    </SettingsRow>
    <SettingsRow v-else-if="!code" :title="t('remote.pages.allow')" :hint="waitsThere ? t('remote.pages.compareThere') : t('remote.pages.allowHint')">
      <KButton size="sm" :disabled="remote.busy" data-action="page-code" @click="remote.newPageCode('')">{{ t("remote.pages.show") }}</KButton>
    </SettingsRow>
    <div v-else class="p-4 flex gap-5 max-md:flex-col max-md:items-center">
      <!-- A scanner needs dark on light, in the dark theme too. -->
      <svg v-if="code.qr && !code.only_here" :viewBox="`0 0 ${code.qr.size} ${code.qr.size}`" class="w-52 h-52 shrink-0 rounded-lg bg-white" role="img" :aria-label="t('remote.pages.qr')" shape-rendering="crispEdges" data-page-qr>
        <path :d="code.qr.path" fill="#000" />
      </svg>
      <div class="flex-1 min-w-0 flex flex-col gap-3 max-md:w-full">
        <p class="kt-text-body text-warm-700 dark:text-warm-200">{{ t("remote.pages.enter") }}</p>
        <p class="font-mono text-3xl tracking-widest select-all text-warm-800 dark:text-warm-100" data-page-code>{{ code.text }}</p>
        <p class="kt-text-caption text-warm-500 dark:text-warm-400">{{ t("remote.pages.left", { time }) }}</p>
        <div v-if="code.link" class="kt-text-caption text-warm-500 dark:text-warm-400">
          <p>{{ t(code.only_here ? "remote.pages.linkHere" : "remote.pages.link") }}</p>
          <p class="mt-0.5 font-mono break-all select-all text-warm-700 dark:text-warm-200" data-page-link>{{ code.link }}</p>
        </div>
        <form v-else class="flex flex-col gap-1.5" @submit.prevent="remote.newPageCode(address.trim())">
          <label class="kt-text-caption text-warm-500 dark:text-warm-400" for="kt-page-address">{{ t("remote.pages.address") }}</label>
          <div class="flex items-center gap-2">
            <el-input id="kt-page-address" v-model="address" size="small" class="flex-1" inputmode="url" autocomplete="off" spellcheck="false" placeholder="https://kt.example.com" data-page-address />
            <KButton size="sm" type="submit" :disabled="remote.busy || !address.trim()" data-action="page-link">{{ t("remote.pages.makeLink") }}</KButton>
          </div>
        </form>
      </div>
    </div>
    <SettingsRow v-if="pages.refused" :title="t('remote.pages.refused', { name: refusedName, n: pages.refused.count })" :hint="t('remote.pages.refusedHint')" :status="relativeTime(pages.refused.at * 1000, locale.locale)" data-page-refused>
      <KButton size="sm" :disabled="remote.busy" data-action="allow-pages" @click="remote.setPublic(true)">{{ t("remote.public.allow") }}</KButton>
    </SettingsRow>
  </SettingsGroup>
</template>

<script setup>
import { computed, ref } from "vue"

import KButton from "@/design/ActionButton.vue"
import { useSecondsLeft } from "@/features/settings/remote/useSecondsLeft"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { useLocaleStore } from "@/platform/i18n/locale"
import { useRemoteAccessStore } from "@/features/settings/remote/remoteAccess"
import { useI18n } from "@/platform/i18n/i18n"
import { relativeTime } from "@/platform/time/relativeTime"

/** The code that lets a page of another website use this KT, and the website that was refused last. */
const { t } = useI18n()
const locale = useLocaleStore()
const remote = useRemoteAccessStore()
const address = ref("")

const pages = computed(() => remote.status.pages)
const code = computed(() => pages.value?.code)
/** A page waits for its answer, which only somebody at the computer can give. */
const waitsThere = computed(() => remote.status.request?.page && !remote.self.at_computer)
/** The same at the computer, once the question was put off. */
const asks = computed(() => (remote.self.at_computer && remote.status.request?.page ? remote.status.request : null))
const refusedName = computed(() => (pages.value.refused.name === "null" ? t("remote.pages.nameless") : pages.value.refused.name))
const left = useSecondsLeft((status) => (status?.pages?.code ?? status?.request)?.seconds_left)
const time = computed(() => `${Math.floor((left.value || 0) / 60)}:${String((left.value || 0) % 60).padStart(2, "0")}`)
</script>
