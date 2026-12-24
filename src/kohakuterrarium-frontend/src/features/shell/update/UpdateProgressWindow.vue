<template>
  <el-dialog v-model="progress.open" :title="progress.phase || t('software.progress.starting')" width="26rem" :close-on-click-modal="false" append-to-body>
    <el-progress :percentage="progress.percent" :status="progress.status === 'ok' ? 'success' : undefined" />
    <p class="mt-3 min-h-4 font-mono kt-text-caption text-warm-500 break-all" data-test="update-message">{{ progress.status === "lost" ? t("software.progress.lost") : progress.message }}</p>
    <p v-if="progress.status === 'ok' && progress.restartRequired" class="mt-3 kt-text-body text-iolite dark:text-iolite-light">{{ t("software.restart") }}</p>
    <template #footer>
      <KButton data-test="update-leave" @click="progress.open = false">{{ t(progress.running ? "software.progress.background" : "common.close") }}</KButton>
    </template>
  </el-dialog>
</template>

<script setup>
import KButton from "@/design/ActionButton.vue"
import { useUpdateProgressStore } from "@/features/shell/update/store/updateProgress"
import { useI18n } from "@/platform/i18n/i18n"

/** How far the update is. Leaving the window while it runs lets it go on in the background. */
const progress = useUpdateProgressStore()
const { t } = useI18n()
</script>
