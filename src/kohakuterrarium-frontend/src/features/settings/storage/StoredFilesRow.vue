<template>
  <SettingsRow :title="title" :hint="hint" :status="summary">
    <template v-if="items.length || rows.length" #default>
      <el-button plain :aria-expanded="open" data-test="stored-list" @click="toggle">{{ t(open ? "settings.stored.hide" : "settings.stored.show") }}</el-button>
    </template>
  </SettingsRow>
  <ul v-if="open && rows.length" class="max-h-[60vh] overflow-y-auto divide-y divide-[var(--v2-line)]">
    <li v-for="{ item, gone } in rows" :key="item.id" class="px-4 py-3 flex items-center gap-3" data-test="stored-item">
      <div class="flex-1 min-w-0">
        <div class="kt-text-body truncate" :class="gone ? 'text-warm-500' : 'text-warm-800 dark:text-warm-100'" :title="item.name">{{ item.title }}</div>
        <div v-for="(line, at) in item.lines" :key="at" class="kt-text-caption text-warm-500" :class="gone && at && 'invisible'">
          <template v-if="gone && !at">{{ t("settings.stored.gone") }}</template>
          <template v-else
            ><span v-for="(part, i) in line" :key="i" class="inline-block mr-1">{{ i < line.length - 1 ? `${part} ·` : part }}</span></template
          >
        </div>
        <div v-if="shownOf(item).length" class="mt-2 flex gap-1.5" :class="gone && 'opacity-50'">
          <img v-for="url in shownOf(item)" :key="url" :src="url" loading="lazy" alt="" class="h-12 w-12 rounded object-cover" @error="gone || broken.add(url)" />
        </div>
      </div>
      <el-button plain :class="gone && 'invisible'" :disabled="busy || gone" :aria-label="t('settings.stored.deleteOf', { name: item.title })" data-test="stored-one" @click="emit('remove', [item])">
        <span class="i-carbon-trash-can" />
      </el-button>
    </li>
  </ul>
  <div v-if="open && items.length" class="px-4 py-3 flex justify-end">
    <el-button type="danger" plain :loading="busy" data-test="stored-all" @click="removeAll">{{ t("settings.stored.all") }}</el-button>
  </div>
</template>

<script setup>
import { reactive, ref, watch } from "vue"
import { ElMessageBox } from "element-plus"

import SettingsRow from "@/design/settings/SettingsRow.vue"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/settingsTexts"

/**
 * Files on the disk the user may delete: what they are, how much, and a list that opens.
 * `items` are `{id, name, title, lines, pictures}`, each line a list of parts that stay
 * whole where it breaks; `name` is the id of the session, for the tooltip; `remove` names those to delete.
 * Deleting one asks nothing; deleting all asks `ask` first, if there is one.
 * What is gone keeps its place in the open list, so that no other row comes under the pointer.
 */
const props = defineProps({
  title: { type: String, required: true },
  hint: { type: String, default: "" },
  summary: { type: String, default: "" },
  items: { type: Array, required: true },
  busy: { type: Boolean, default: false },
  ask: { type: String, default: "" },
})
const emit = defineEmits(["remove"])

const { t } = useI18n()
const open = ref(false)
const rows = ref([])
let keepsPlaces = false
const broken = reactive(new Set())
const shownOf = (item) => (item.pictures || []).filter((url) => !broken.has(url))

function listAgain() {
  rows.value = props.items.map((item) => ({ item, gone: false }))
}

function toggle() {
  open.value = !open.value
  keepsPlaces = open.value
  listAgain()
}

async function removeAll() {
  const chosen = [...props.items]
  if (props.ask) {
    const buttons = { confirmButtonText: t("common.delete"), cancelButtonText: t("common.cancel") }
    try {
      await ElMessageBox.confirm(props.ask, t("settings.stored.all"), { type: "warning", ...buttons })
    } catch {
      return
    }
  }
  keepsPlaces = false
  emit("remove", chosen)
}

watch(
  () => props.items,
  (items) => {
    if (!keepsPlaces) listAgain()
    else {
      const left = new Map(items.map((item) => [item.id, item]))
      const listed = new Set(rows.value.map(({ item }) => item.id))
      const kept = rows.value.map(({ item }) => ({ item: left.get(item.id) || item, gone: !left.has(item.id) }))
      rows.value = [...kept, ...items.filter((item) => !listed.has(item.id)).map((item) => ({ item, gone: false }))]
    }
    keepsPlaces = open.value
  },
)
listAgain()
</script>
