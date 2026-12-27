<template>
  <SettingsGroup v-if="left" data-place="left-files" :title="t('settings.stored.title')">
    <StoredFilesRow :title="t('settings.left.row')" :hint="t('settings.left.hint')" :summary="summary" :items="items" :busy="busy" :ask="ask" @remove="remove" />
    <OldFilesRow @deleted="emit('deleted')" />
    <BudCopiesRow />
    <OldCopiesRow />
  </SettingsGroup>
</template>

<script setup>
import { computed, onActivated, onMounted, ref } from "vue"
import { ElMessage } from "element-plus"

import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import BudCopiesRow from "@/features/settings/storage/BudCopiesRow.vue"
import OldCopiesRow from "@/features/settings/storage/OldCopiesRow.vue"
import OldFilesRow from "@/features/settings/storage/OldFilesRow.vue"
import { calledOf } from "@/features/settings/storage/calledOf"
import StoredFilesRow from "@/features/settings/storage/StoredFilesRow.vue"
import { savedPicture } from "@/features/canvas/store/pearlsApi"
import { formatBytes } from "@/features/chat/composer/chatAttachments"
import { leftFilesAPI } from "@/features/settings/storage/leftFilesApi"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"
import { sentences } from "@/platform/i18n/sentences"
import { relativeTime } from "@/platform/time/relativeTime"
import "@/platform/i18n/settingsTexts"

/** What sessions left behind on this disk: how much it is, of which sessions, and its deletion. */
const emit = defineEmits(["deleted"])
const { t, locale } = useI18n()
const left = ref(null)
const busy = ref(false)

const amount = ({ files, bytes }) => t("settings.left.files", { n: files, size: formatBytes(bytes) })
const summary = computed(() => {
  const count = left.value.items.length
  return count ? `${amount(left.value)} · ${t("settings.left.sessions", { n: count })}` : t("settings.left.none")
})
const items = computed(() => left.value.items.map((item) => ({ id: item.id, name: item.name, title: calledOf(item, (item.last_changed || NaN) * 1000, locale.value), lines: linesOf(item), pictures: item.samples.map(savedPicture) })))

const ask = computed(() => {
  const shown = left.value.items.some((item) => item.maybe_shown)
  return sentences(t("settings.left.ask", { what: amount(left.value) }), shown && t("settings.left.maybe"))
})

function linesOf(item) {
  const age = relativeTime((item.last_changed || NaN) * 1000, locale.value)
  const note = item.kind === "before_upgrade" ? t("settings.left.before") : item.maybe_shown && t("settings.left.maybe")
  return [[amount(item), age].filter(Boolean), note && [note]].filter(Boolean)
}

async function remove(chosen) {
  busy.value = true
  try {
    left.value = await leftFilesAPI.remove(chosen.map((item) => item.id))
    emit("deleted")
    if (left.value.kept.length) ElMessage.warning(t("settings.left.kept"))
  } catch (err) {
    ElMessage.error(apiErrorDetail(err))
  } finally {
    busy.value = false
  }
}

async function load() {
  try {
    left.value = await leftFilesAPI.list()
  } catch {
    /* A server without the list shows none. */
  }
}
onMounted(load)
onActivated(load)
</script>
