<template>
  <div class="flex flex-col gap-6" data-test="setup-section">
    <p v-if="!view" class="m-0 kt-text-body" :class="setup.failed ? 'text-[var(--kg-ink-coral)]' : 'text-warm-500'">{{ t(setup.failed ? "setup.unreachable" : "common.loading") }}</p>
    <SetupScreen v-else-if="view.audience === 'guest'" again class="!mx-0" />
    <template v-else>
      <SettingsGroup data-place="learn">
        <SettingsRow :title="view.texts.tutorial_title.text" :hint="view.texts.tutorial.text">
          <KButton data-test="setup-tutorial" data-control="lessons.begin" :disabled="busy" @click="run(() => openTutorial())">{{ t("setup.startTutorial") }}</KButton>
        </SettingsRow>
        <SettingsRow v-if="view.connected" :title="view.texts.demo_title.text" :hint="view.texts.demo.text">
          <KButton data-test="setup-start-demo" :disabled="busy" @click="run(() => openTutorial({ demo: true }))">{{ t("setup.startDemo") }}</KButton>
        </SettingsRow>
        <SettingsRow v-if="view.practice" :title="t('setup.practice')" :hint="view.practice">
          <KButton data-test="setup-remove-practice" :disabled="busy" @click="removePractice">{{ t("setup.removePractice") }}</KButton>
        </SettingsRow>
      </SettingsGroup>
      <p v-if="error" class="m-0 kt-text-body text-[var(--kg-ink-coral)]" role="alert" data-test="setup-section-error">{{ error }}</p>
    </template>
    <SettingsGroup v-if="shown.length" data-place="lessons" :title="t('lesson.all')" :description="t('lesson.all.hint')">
      <SettingsRow v-for="id in shown" :key="id" :title="t(`lesson.${id}.title`)" :hint="t(`lesson.${id}.after`)">
        <KButton :aria-label="`${t('lesson.begin')}: ${t(`lesson.${id}.title`)}`" :data-test="`setup-lesson-${id}`" @click="askLesson(id, t)">{{ t("lesson.begin") }}</KButton>
      </SettingsRow>
    </SettingsGroup>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"
import { ElMessageBox } from "element-plus"

import KButton from "@/design/ActionButton.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import SetupScreen from "@/features/setup/screen/SetupScreen.vue"
import { LESSONS, askLesson, hasLesson } from "@/features/pointing/lessons/lessons"
import { errorOf, openTutorial } from "@/features/setup/sessions"
import { setupAPI } from "@/features/setup/setupApi"
import { loadSetup, setup } from "@/features/setup/state"
import { useI18n } from "@/platform/i18n/i18n"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

/** The tutorial with its practice folder, the demo, and the lessons on the pages. */
const { t } = useI18n()
const busy = ref(false)
const error = ref("")
const view = computed(() => setup.view)
const shown = computed(() => Object.keys(LESSONS).filter(hasLesson))

async function run(work) {
  if (busy.value) return
  busy.value = true
  error.value = ""
  try {
    await work()
    await loadSetup()
  } catch (err) {
    error.value = errorOf(err)
  } finally {
    busy.value = false
  }
}

async function removePractice() {
  try {
    await ElMessageBox.confirm(t("setup.removePracticeBody", { path: view.value.practice }), t("setup.removePractice"), {
      type: "warning",
      confirmButtonText: t("common.delete"),
      cancelButtonText: t("common.cancel"),
    })
  } catch {
    return
  }
  await run(() => setupAPI.tutorialStep("remove"))
}

loadSetup()
useServerChanged(["settings"], loadSetup)
</script>
