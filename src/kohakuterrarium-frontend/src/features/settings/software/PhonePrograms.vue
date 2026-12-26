<template>
  <SettingsGroup v-if="programs.length" data-place="app-programs" data-test="phone-programs">
    <SettingsRow :title="t('phonePrograms.title')" :hint="names">
      <KButton size="sm" icon="i-carbon-document" data-test="phone-programs-show" @click="open = true">{{ t("phonePrograms.show") }}</KButton>
    </SettingsRow>
    <el-dialog v-model="open" :title="t('phonePrograms.title')" width="min(42rem, calc(100% - 2rem))" align-center append-to-body>
      <div class="flex flex-col gap-3" data-test="phone-programs-texts">
        <p class="m-0 kt-text-body text-warm-600 dark:text-warm-300">
          {{ t("phonePrograms.source", { file: SOURCES }) }}
          <a :href="RELEASES" target="_blank" rel="noopener noreferrer" class="text-iolite dark:text-iolite-light" data-test="phone-programs-source">{{ t("phonePrograms.releases") }}</a>
        </p>
        <details v-for="one in programs" :key="one.name" class="rounded-lg border border-solid border-warm-200 dark:border-warm-700 px-3" :data-test="`phone-program-${one.name}`">
          <FoldSummary class="min-h-11 kt-text-body"
            ><span class="text-warm-800 dark:text-warm-100">{{ one.name }} {{ one.version }}</span> · {{ one.licence }}</FoldSummary
          >
          <pre class="m-0 pb-3 kt-text-caption font-mono whitespace-pre-wrap break-words text-warm-600 dark:text-warm-300">{{ one.text }}</pre>
        </details>
      </div>
    </el-dialog>
  </SettingsGroup>
</template>

<script setup>
import { ref } from "vue"
import { ElDialog } from "element-plus"

import KButton from "@/design/ActionButton.vue"
import FoldSummary from "@/design/FoldSummary.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { programsOfApp } from "@/platform/device/phoneHands"
import { useI18n } from "@/platform/i18n/i18n"

/** The programs of others in the KT app of a phone: their licences, and where their source is. Nothing elsewhere. */
const RELEASES = "https://github.com/Kohaku-Lab/KohakuTerrarium/releases"
// The workflow `android.yml` puts it beside the app.
const SOURCES = "…-android-programs-sources.tar"

const { t } = useI18n()
const programs = programsOfApp()
const names = programs.map((one) => one.name).join(", ")
const open = ref(false)
</script>
