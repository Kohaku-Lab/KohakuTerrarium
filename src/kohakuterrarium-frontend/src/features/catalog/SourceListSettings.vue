<template>
  <el-dialog v-model="visible" :title="t('library.sources')" width="560px" align-center :close-on-click-modal="true" @close="$emit('close')">
    <div class="flex flex-col gap-4 kt-text-body">
      <p class="text-warm-500 kt-text-caption">{{ t("library.sources.hint", { file: "registry.yaml" }) }}</p>

      <!-- List -->
      <ul class="list-none flex flex-col gap-1.5">
        <li v-for="src in marketplace.sources" :key="src.url" class="flex items-center gap-2 rounded border border-warm-200 dark:border-warm-700 px-2.5 py-1.5">
          <span class="i-carbon-link text-warm-400 dark:text-warm-500 kt-text-body shrink-0" aria-hidden="true" />
          <div class="flex-1 min-w-0">
            <div class="font-medium text-warm-700 dark:text-warm-300 kt-text-body truncate">{{ src.alias }}</div>
            <div class="font-mono kt-text-caption text-warm-500 truncate">{{ src.url }}</div>
          </div>
          <button v-if="src.alias !== 'default'" type="button" class="btn-icon !w-6 !h-6" :title="t('library.sources.removeOf', { name: src.alias })" @click="onRemove(src)">
            <span class="i-carbon-trash-can kt-text-body" />
          </button>
        </li>
        <li v-if="!marketplace.sources.length" class="text-warm-400 italic kt-text-caption py-2 text-center">{{ t("library.sources.none") }}</li>
      </ul>

      <!-- Add form -->
      <section class="border-t border-warm-200 dark:border-warm-700 pt-3 flex flex-col gap-2">
        <label class="kt-text-micro uppercase tracking-wider text-warm-500">{{ t("library.sources.add") }}</label>
        <input :aria-label="t('library.sources.add')" v-model="form.url" type="url" class="input-field font-mono" placeholder="https://raw.githubusercontent.com/<owner>/<repo>/main/registry.yaml" />
        <input v-model="form.alias" type="text" class="input-field" :placeholder="t('library.sources.alias')" />
        <p v-if="errorMessage" class="text-coral kt-text-caption">{{ errorMessage }}</p>
        <div class="flex items-center justify-end gap-2">
          <el-button size="small" :disabled="!form.url.trim() || busy" :loading="busy" type="primary" @click="onAdd">
            <span class="i-carbon-add kt-text-body mr-1" />
            {{ t("library.sources.addDo") }}
          </el-button>
        </div>
      </section>
    </div>

    <template #footer>
      <el-button size="small" @click="$emit('close')">{{ t("library.close") }}</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, reactive, ref } from "vue"
import { ElMessageBox } from "element-plus"

import { useMarketplaceStore } from "@/features/catalog/store/marketplace"
import { useI18n } from "@/platform/i18n/i18n"

const props = defineProps({
  open: { type: Boolean, default: false },
})
const emit = defineEmits(["close"])

const { t } = useI18n()
const marketplace = useMarketplaceStore()

const form = reactive({ url: "", alias: "" })
const errorMessage = ref("")
const busy = ref(false)

const visible = computed({
  get: () => props.open,
  set: (v) => {
    if (!v) emit("close")
  },
})

async function onAdd() {
  busy.value = true
  errorMessage.value = ""
  try {
    await marketplace.addSource({ url: form.url.trim(), alias: form.alias.trim() || null })
    form.url = ""
    form.alias = ""
  } catch (err) {
    errorMessage.value = err?.response?.data?.detail || err?.message || String(err)
  } finally {
    busy.value = false
  }
}

async function onRemove(src) {
  try {
    await ElMessageBox.confirm(t("library.sources.removeAsk", { name: src.alias }), t("library.confirm"), {
      type: "warning",
      confirmButtonText: t("library.sources.remove"),
      cancelButtonText: t("library.cancel"),
    })
  } catch {
    return
  }
  try {
    await marketplace.removeSource(src.alias)
  } catch (err) {
    errorMessage.value = err?.response?.data?.detail || err?.message || String(err)
  }
}
</script>
