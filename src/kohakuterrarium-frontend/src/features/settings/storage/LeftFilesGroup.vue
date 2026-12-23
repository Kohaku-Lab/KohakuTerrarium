<template>
  <SettingsGroup v-if="left" data-place="left-files" :title="t('settings.left.title')">
    <SettingsRow :title="t('settings.left.row')" :hint="t('settings.left.hint')" :status="summary">
      <template v-if="left.items.length">
        <el-button plain :aria-expanded="open" data-test="left-list" @click="open = !open">{{ t(open ? "settings.left.hide" : "settings.left.show") }}</el-button>
        <el-button type="danger" plain :loading="busy" data-test="left-all" @click="remove(left.items)">{{ t("settings.left.all") }}</el-button>
      </template>
    </SettingsRow>
    <ul v-if="open && left.items.length" class="max-h-[60vh] overflow-y-auto divide-y divide-[var(--v2-line)]">
      <li v-for="item in left.items" :key="item.id" class="px-4 py-3 flex items-center gap-3" data-test="left-item">
        <div class="flex-1 min-w-0">
          <div class="kt-text-body text-warm-800 dark:text-warm-100 truncate" :title="item.name">{{ item.title || item.name }}</div>
          <div class="kt-text-caption text-warm-500">{{ describe(item) }}</div>
          <div v-if="noteOf(item)" class="kt-text-caption text-warm-500">{{ noteOf(item) }}</div>
          <div v-if="shownOf(item).length" class="mt-2 flex gap-1.5">
            <img v-for="picture in shownOf(item)" :key="picture.artifact" :src="savedPicture(picture)" loading="lazy" alt="" class="h-12 w-12 rounded object-cover" @error="broken.add(savedPicture(picture))" />
          </div>
        </div>
        <el-button plain :disabled="busy" :aria-label="t('settings.left.deleteOf', { name: item.title || item.name })" data-test="left-one" @click="remove([item])">
          <span class="i-carbon-trash-can" />
        </el-button>
      </li>
    </ul>
  </SettingsGroup>
</template>

<script setup>
import { computed, onActivated, onMounted, reactive, ref } from "vue"
import { ElMessage, ElMessageBox } from "element-plus"

import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { savedPicture } from "@/features/canvas/store/pearlsApi"
import { formatBytes } from "@/features/chat/composer/chatAttachments"
import { leftFilesAPI } from "@/features/settings/storage/leftFilesApi"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"
import { relativeTime } from "@/platform/time/relativeTime"
import "@/platform/i18n/settingsTexts"

/** What sessions left behind on this disk: how much it is, which sessions, and its deletion. */
const { t, locale } = useI18n()
const left = ref(null)
const open = ref(false)
const busy = ref(false)
const broken = reactive(new Set())

const amount = ({ files, bytes }) => t("settings.left.files", { n: files, size: formatBytes(bytes) })
const summary = computed(() => {
  const { items } = left.value
  return items.length ? `${amount(left.value)} · ${t("settings.left.sessions", { n: items.length })}` : t("settings.left.none")
})
const describe = (item) => [amount(item), relativeTime((item.last_changed || NaN) * 1000, locale.value)].filter(Boolean).join(" · ")
const shownOf = (item) => item.samples.filter((picture) => !broken.has(savedPicture(picture)))

function noteOf(item) {
  if (item.kind === "before_upgrade") return t("settings.left.before")
  return item.maybe_shown ? t("settings.left.maybe") : ""
}

async function remove(items) {
  const total = {
    files: items.reduce((sum, item) => sum + item.files, 0),
    bytes: items.reduce((sum, item) => sum + item.bytes, 0),
  }
  const said = [t("settings.left.ask", { what: amount(total) })]
  if (items.some((item) => item.maybe_shown)) said.push(t("settings.left.maybe"))
  try {
    await ElMessageBox.confirm(said.join(" "), t("common.delete"), {
      type: "warning",
      confirmButtonText: t("common.delete"),
      cancelButtonText: t("common.cancel"),
    })
  } catch {
    return
  }
  busy.value = true
  try {
    left.value = await leftFilesAPI.remove(items.map((item) => item.id))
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
