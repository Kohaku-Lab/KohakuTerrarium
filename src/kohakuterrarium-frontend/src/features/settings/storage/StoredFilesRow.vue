<template>
  <SettingsRow :title="title" :hint="hint" :status="summary">
    <template v-if="items.length" #default>
      <el-button plain :aria-expanded="open" data-test="stored-list" @click="open = !open">{{ t(open ? "settings.stored.hide" : "settings.stored.show") }}</el-button>
    </template>
  </SettingsRow>
  <ul v-if="open && items.length" class="max-h-[60vh] overflow-y-auto divide-y divide-[var(--v2-line)]">
    <li v-for="item in items" :key="item.id" class="px-4 py-3 flex items-center gap-3" data-test="stored-item">
      <div class="flex-1 min-w-0">
        <div class="kt-text-body text-warm-800 dark:text-warm-100 truncate" :title="item.name">{{ item.title || item.name }}</div>
        <div v-for="line in item.lines" :key="line" class="kt-text-caption text-warm-500">{{ line }}</div>
        <div v-if="shownOf(item).length" class="mt-2 flex gap-1.5">
          <img v-for="url in shownOf(item)" :key="url" :src="url" loading="lazy" alt="" class="h-12 w-12 rounded object-cover" @error="broken.add(url)" />
        </div>
      </div>
      <el-button plain :disabled="busy" :aria-label="t('settings.stored.deleteOf', { name: item.title || item.name })" data-test="stored-one" @click="emit('remove', [item])">
        <span class="i-carbon-trash-can" />
      </el-button>
    </li>
  </ul>
  <div v-if="open && items.length" class="px-4 py-3 flex justify-end">
    <el-button type="danger" plain :loading="busy" data-test="stored-all" @click="removeAll">{{ t("settings.stored.all") }}</el-button>
  </div>
</template>

<script setup>
import { reactive, ref } from "vue"
import { ElMessageBox } from "element-plus"

import SettingsRow from "@/design/settings/SettingsRow.vue"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/settingsTexts"

/**
 * Files on the disk the user may delete: what they are, how much, and a list that opens.
 * `items` are `{id, name, title, lines, pictures}`; `remove` names those to delete.
 * Deleting all of them asks first, with `question` when it is given.
 */
const props = defineProps({
  title: { type: String, required: true },
  hint: { type: String, default: "" },
  summary: { type: String, default: "" },
  question: { type: String, default: "" },
  items: { type: Array, required: true },
  busy: { type: Boolean, default: false },
})
const emit = defineEmits(["remove"])

const { t } = useI18n()
const open = ref(false)
const broken = reactive(new Set())

async function removeAll() {
  const chosen = props.items
  try {
    await ElMessageBox.confirm(props.question || t("settings.stored.ask"), props.title, {
      type: "warning",
      confirmButtonText: t("settings.stored.all"),
      cancelButtonText: t("common.cancel"),
    })
  } catch {
    return
  }
  emit("remove", chosen)
}

const shownOf = (item) => (item.pictures || []).filter((url) => !broken.has(url))
</script>
