<template>
  <SettingsGroup v-if="deleted.known" data-place="recently-deleted" :title="t('recentlyDeleted.title')" data-test="settings-deleted">
    <SettingsRow :title="t('recentlyDeleted.room')" :status="summary">
      <el-button v-if="deleted.count" type="danger" plain :loading="emptying" data-test="deleted-empty" @click="empty">{{ t("recentlyDeleted.empty") }}</el-button>
    </SettingsRow>
    <SettingsRow v-if="auth.mayChangeHost" :title="t('recentlyDeleted.kept')" :hint="t('recentlyDeleted.keptHint')">
      <NumberInput v-model="days" :min="0" :max="3650" :precision="0" :disabled="saving" :aria-label="t('recentlyDeleted.daysOf')" data-test="deleted-days" @change="save" />
    </SettingsRow>
  </SettingsGroup>
</template>

<script setup>
import { computed, onActivated, onMounted, ref, watch } from "vue"
import { ElMessage, ElMessageBox } from "element-plus"

import NumberInput from "@/design/form/NumberInput.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { formatBytes } from "@/features/chat/composer/chatAttachments"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useAuthStore } from "@/platform/hosts/auth"
import { useRecentlyDeletedStore } from "@/state/sessions/saved/recentlyDeleted"
import { useI18n } from "@/platform/i18n/i18n"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"
import "@/platform/i18n/deletionTexts"
import "@/platform/i18n/settingsTexts"

/** What the deleted sessions that can still come back take on the disk, their end, and for how many days they are kept. */
const emit = defineEmits(["deleted"])
const { t } = useI18n()
const auth = useAuthStore()
const deleted = useRecentlyDeletedStore()
const days = ref(0)
const saving = ref(false)
const emptying = ref(false)

const summary = computed(() => (deleted.count ? t("settings.old.sessions", { n: deleted.count, size: formatBytes(deleted.bytes) }) : t("settings.left.none")))

async function empty() {
  const buttons = { confirmButtonText: t("recentlyDeleted.end"), cancelButtonText: t("common.cancel") }
  try {
    await ElMessageBox.confirm(t("recentlyDeleted.askEmpty", { size: formatBytes(deleted.bytes) }), t("recentlyDeleted.empty"), { type: "warning", ...buttons })
  } catch {
    return
  }
  emptying.value = true
  try {
    const held = await deleted.end(deleted.items.map((one) => one.id))
    if (held.length) ElMessage.warning(t("recentlyDeleted.held", { names: held.join(", ") }))
    emit("deleted")
  } catch (err) {
    ElMessage.error(apiErrorDetail(err))
  } finally {
    emptying.value = false
  }
}

async function save(value) {
  // An emptied field is no answer; 0 is one, and has to be typed.
  if (!Number.isInteger(value)) {
    days.value = deleted.days
    return
  }
  saving.value = true
  try {
    await deleted.keepFor(value)
  } catch (err) {
    days.value = deleted.days
    ElMessage.error(apiErrorDetail(err))
  } finally {
    saving.value = false
  }
}

watch(
  () => deleted.days,
  (now) => (days.value = now),
  { immediate: true },
)
onMounted(deleted.load)
onActivated(deleted.load)
useServerChanged(["saved_sessions"], deleted.load)
</script>
