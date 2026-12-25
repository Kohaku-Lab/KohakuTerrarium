<template>
  <el-collapse v-model="expanded" class="installed-pkg-collapse">
    <el-collapse-item v-for="pkg in packages" :key="pkg.path || pkg.name" :name="pkg.path || pkg.name">
      <!-- Header row — name, version, badges, action buttons.
           ``$event.stopPropagation()`` on each button so clicking
           Update / Uninstall doesn't also toggle the expand state. -->
      <template #title>
        <div class="flex items-center gap-2 w-full pr-2 tight:gap-y-0" :class="pkg.editable ? '' : 'tight:flex-wrap'">
          <div class="w-7 h-7 rounded-md flex items-center justify-center shrink-0 bg-gradient-to-br" :class="gradientFor(pkg)">
            <span class="i-carbon-cube text-white kt-text-body" aria-hidden="true" />
          </div>

          <div class="flex-1 min-w-0 flex items-center gap-2 flex-wrap tight:basis-[calc(100%-2.25rem)]">
            <span class="kt-text-body font-semibold text-warm-800 dark:text-warm-200 truncate">
              {{ packageName(pkg, t) }}
            </span>
            <span v-if="!pkg.missing" class="kt-text-caption font-mono text-warm-500">
              {{ pkg.version || "?" }}
            </span>
            <span v-if="pkg.missing" class="kt-text-caption text-coral" data-test="link-missing">
              <span class="i-carbon-warning-alt kt-text-body mr-0.5" />
              {{ t("library.link.missing") }}
            </span>
            <span v-if="pkg.problem" class="kt-text-caption text-coral min-w-0 [overflow-wrap:anywhere]" data-test="problem">
              <span class="i-carbon-warning-alt kt-text-body mr-0.5" />
              {{ inPageLanguage(pkg.problem, "text") }}
            </span>
            <span v-if="pkg.lacks?.length" class="kt-text-caption text-coral" data-test="lacks">
              <span class="i-carbon-warning-alt kt-text-body mr-0.5" />
              {{ t("library.lacks", { names: pkg.lacks.join(", ") }) }}
            </span>
            <span v-if="pkg.editable && !pkg.local" class="chip-iolite !kt-text-caption" :title="t('library.editable.hint')">{{ t("library.editable") }}</span>
            <span v-if="latestFor(pkg) && pkg.editable" class="kt-text-caption text-warm-500" data-test="newer-than-link">{{ t("library.update.linked", { version: latestFor(pkg) }) }}</span>
            <span v-else-if="latestFor(pkg) || pkg.newer" class="chip-aqua !kt-text-caption" data-test="newer" :title="updateTitle(pkg)">
              <span class="i-carbon-arrow-up kt-text-body mr-0.5" />
              {{ latestFor(pkg) ? t("library.update.to", { version: latestFor(pkg) }) : t("library.update.newerState") }}
            </span>
            <span v-if="!pkg.local && pkg.manifest_name && pkg.manifest_name !== pkg.name" class="kt-text-caption text-warm-500 truncate" :title="t('library.manifest', { name: pkg.manifest_name })"> ({{ pkg.manifest_name }}) </span>
            <span v-if="uiRecord(pkg)" class="chip-iolite !kt-text-caption" data-test="ui-chip" :title="uiTitle(uiRecord(pkg))">{{ t("library.ui.chip") }}</span>
            <span v-if="uiProblem(uiRecord(pkg))" class="kt-text-caption text-coral truncate" data-test="ui-problem" :title="uiProblem(uiRecord(pkg))">
              <span class="i-carbon-warning-alt kt-text-body mr-0.5" />
              {{ uiProblem(uiRecord(pkg)) }}
            </span>
          </div>

          <div v-if="auth.mayChangeHost" class="flex items-center gap-1 shrink-0" :class="pkg.editable ? '' : 'tight:w-full tight:pl-7'" @click.stop>
            <el-switch :aria-label="t('library.ui.allow', { name: pkg.name })" v-if="uiRecord(pkg)" size="small" data-test="ui-toggle" :model-value="uiRecord(pkg).enabled" :loading="uiBusy.has(pkg.name)" :disabled="Boolean(uiRecord(pkg).error)" :title="t('library.ui.allow', { name: pkg.name })" @change="(value) => toggleUi(pkg, value)" />
            <button v-if="pkg.editable && !pkg.missing && !compact && !elsewhere" type="button" class="btn-ghost !kt-text-body" data-test="open-studio" @click="$emit('open-studio', pkg)">
              <span class="i-carbon-tool-box kt-text-body mr-1" />
              {{ t("library.openStudio") }}
            </button>
            <button v-if="!pkg.editable && !elsewhere" type="button" class="btn-ghost !kt-text-body" data-test="edit-files" :title="t('library.editFiles', { name: pkg.name })" @click="$emit('edit-files', pkg)">
              <span class="i-carbon-edit kt-text-body" />
            </button>
            <button v-if="canUpdate(pkg)" type="button" class="kt-tap-around btn-primary !min-h-7 !py-0.5 !px-1.5 !kt-text-body" :disabled="updatingSet.has(pkg.name)" :title="updateTitle(pkg)" data-test="update" @click="$emit('update', pkg)">
              <span :class="updatingSet.has(pkg.name) ? 'i-carbon-renew kohaku-pulse' : 'i-carbon-arrow-up'" class="kt-text-body mr-1" />
              {{ pkg.lacks?.length ? t("library.lacks.get") : t("library.update") }}
            </button>
            <button v-if="!pkg.local" type="button" class="btn-ghost !kt-text-body text-coral" data-test="uninstall" :title="t('library.uninstall.of', { name: pkg.name })" @click="$emit('uninstall', pkg)">
              <span class="i-carbon-trash-can kt-text-body" />
            </button>
          </div>
        </div>
      </template>

      <!-- Body — contributions grouped by manifest slot.  Shown only
           when expanded (default Element Plus accordion behavior). -->
      <div class="flex flex-col gap-3 px-1 pt-1 pb-2 kt-text-caption">
        <p v-if="describe(pkg)" class="text-warm-600 dark:text-warm-400 leading-snug break-words">
          {{ describe(pkg) }}
        </p>

        <div class="flex items-center gap-1 kt-text-caption font-mono text-warm-500"><span class="i-carbon-folder kt-text-body shrink-0" /><PathText :path="pkg.path" /></div>
        <p v-if="pkg.missing" class="text-warm-600 dark:text-warm-400 leading-snug break-words">
          {{ t("library.link.missing.hint", { command: `kt config moved "${pkg.path}" …` }) }}
        </p>

        <div v-for="slot in nonEmptySlots(pkg)" :key="slot.key" class="flex flex-col gap-1">
          <div class="flex items-center gap-1.5 kt-text-micro uppercase tracking-wider text-warm-500">
            <span :class="slot.icon" class="kt-text-caption" aria-hidden="true" />
            <span>{{ t(`library.part.${slot.key}`) }}</span>
            <span class="text-warm-400 dark:text-warm-500 normal-case tracking-normal">({{ slot.items.length }})</span>
          </div>
          <ul class="flex flex-col gap-0.5 pl-5">
            <li v-for="(item, i) in slot.items" :key="`${slot.key}:${itemName(item) || i}`" class="kt-text-body text-warm-700 dark:text-warm-300 [overflow-wrap:anywhere]">
              <span class="font-medium">{{ itemName(item) || "?" }}</span>
              <span v-if="itemSubtitle(item)" class="text-warm-500 font-mono ml-2">
                {{ itemSubtitle(item) }}
              </span>
              <span v-if="itemDescription(item)" class="text-warm-500 ml-2"> — {{ itemDescription(item) }} </span>
              <button v-if="slot.mode && itemRef(pkg, slot.key, item) && !pkg.missing && !elsewhere" type="button" class="ml-2 inline-flex items-center gap-1 text-iolite dark:text-iolite-light hover:underline" :data-test="`package-run-${itemName(item)}`" @click="$emit('run', { mode: slot.mode, config: itemRef(pkg, slot.key, item) })"><span class="i-carbon-play" aria-hidden="true" />{{ t("studioApp.run.label") }}</button>
            </li>
          </ul>
        </div>

        <div v-if="!pkg.missing && !hasAnyContribution(pkg)" class="kt-text-caption text-warm-400 italic text-center py-2">{{ t("library.noParts") }}</div>
      </div>
    </el-collapse-item>
  </el-collapse>
</template>

<script setup>
import { reactive, ref, watch } from "vue"
import { ElMessage } from "element-plus"

import PathText from "@/design/PathText.vue"
import { setUiExtensionEnabled } from "@/ext/host/loader"
import { findPackage } from "@/ext/host/state"
import { packageName } from "@/features/catalog/packageName"
import { plain, updateFor } from "@/features/catalog/updates"
import { useShellKind } from "@/platform/device/useShellKind"
import { useAuthStore } from "@/platform/hosts/auth"
import { inPageLanguage } from "@/platform/api/said"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/studioTexts"

const props = defineProps({
  packages: { type: Array, required: true },
  // Marketplace store for "update available" badge resolution.
  marketplaceByName: { type: Function, required: true },
  updatingSet: { type: Object, required: true }, // Set<string>
  /** They are on another machine: nothing of them is opened or shown in this page. */
  elsewhere: { type: Boolean, default: false },
  /** The name of a package that was just installed: it is shown open. */
  fresh: { type: String, default: "" },
})

/** `run` carries `{mode, config}`: what to start and where it is. */
defineEmits(["update", "uninstall", "edit-files", "open-studio", "run"])

const auth = useAuthStore()
// The compact shell has no Studio.
const { compact } = useShellKind()
const { t, describe } = useI18n()

// Empty array — accordion starts fully collapsed.  Multi-open mode is
// the default for el-collapse without :accordion="true", so users can
// have several packages open at once for side-by-side comparison.
const expanded = ref([])
watch(
  () => props.packages.find((pkg) => props.fresh && pkg.name === props.fresh),
  (pkg) => {
    const key = pkg && (pkg.path || pkg.name)
    if (key && !expanded.value.includes(key)) expanded.value = [...expanded.value, key]
  },
  { immediate: true },
)

// Manifest slots we surface in the accordion body, in the order users
// most often care about.  ``key`` matches the field in the package
// dict returned by ``packages.walk.list_packages``.
const SLOTS = [
  { key: "creatures", icon: "i-carbon-bot", mode: "creature" },
  { key: "terrariums", icon: "i-carbon-network-3", mode: "terrarium" },
  { key: "tools", icon: "i-carbon-tools" },
  { key: "plugins", icon: "i-carbon-plug" },
  { key: "subagents", icon: "i-carbon-flow" },
  { key: "llm_presets", icon: "i-carbon-machine-learning-model" },
  { key: "io", icon: "i-carbon-arrows-horizontal" },
  { key: "triggers", icon: "i-carbon-event" },
  { key: "skills", icon: "i-carbon-book" },
  { key: "commands", icon: "i-carbon-terminal" },
  { key: "user_commands", icon: "i-carbon-cursor-1" },
  { key: "prompts", icon: "i-carbon-paragraph" },
]

function nonEmptySlots(pkg) {
  const out = []
  for (const def of SLOTS) {
    const arr = pkg[def.key]
    if (Array.isArray(arr) && arr.length > 0) out.push({ ...def, items: arr })
  }
  return out
}

function hasAnyContribution(pkg) {
  return nonEmptySlots(pkg).length > 0
}

// Manifest entries are either bare strings or {name, module, class, description, ...} dicts.
function itemName(item) {
  if (typeof item === "string") return item
  if (item && typeof item === "object") return item.name || item.id || ""
  return ""
}
/** The `@package/…` address of a creature or terrarium, "" when its entry names none. */
function itemRef(pkg, kind, item) {
  const place = item?.path || itemName(item)
  if (!place) return ""
  return `@${pkg.name}/${place.includes("/") ? place : `${kind}/${place}`}`
}
function itemSubtitle(item) {
  if (!item || typeof item !== "object") return ""
  const m = item.module
  const c = item.class || item.class_name
  if (m && c) return `${m}:${c}`
  if (m) return m
  if (c) return c
  return ""
}
function itemDescription(item) {
  if (!item || typeof item !== "object") return ""
  const d = describe(item)
  return typeof d === "string" ? d : ""
}

/** The version there is beyond the installed one, "" without one or when a repository has only a newer state. The package may be installed under another name than its manifest gives. */
function latestFor(pkg) {
  if (pkg.missing) return ""
  return pkg.newer?.version || plain(updateFor(pkg, props.marketplaceByName(pkg.name) || props.marketplaceByName(pkg.manifest_name)))
}
/** Whether there is a newer version to ask for, or a library to fetch. */
function canUpdate(pkg) {
  // A machine with an older KT does not say whether it `updates`.
  const updates = pkg.updates ?? !pkg.editable
  return Boolean(updates || pkg.lacks?.length || (!pkg.editable && latestFor(pkg)))
}
function updateTitle(pkg) {
  if (pkg.lacks?.length) return t("library.lacks", { names: pkg.lacks.join(", ") })
  const version = latestFor(pkg)
  if (!version) return t("library.update.pull")
  return t(pkg.updates ? "library.update.toDo" : "library.update.instead", { version })
}

const uiBusy = reactive(new Set())

/** The host's UI-extension record for an installed package, or ``null``. */
function uiRecord(pkg) {
  return props.elsewhere ? null : findPackage(pkg.name)
}
function uiTitle(record) {
  const kinds = (record.contributes || []).map((c) => `${c.kind}: ${c.label}`)
  return kinds.length ? kinds.join("\n") : t("library.ui.title")
}
function uiProblem(record) {
  if (!record) return ""
  if (record.status === "error" || record.status === "incompatible") return record.loadError || record.status
  return ""
}
async function toggleUi(pkg, value) {
  uiBusy.add(pkg.name)
  try {
    await setUiExtensionEnabled(pkg.name, value)
  } catch (err) {
    ElMessage.error(err?.response?.data?.detail?.message || err?.message || t("library.ui.failed"))
  } finally {
    uiBusy.delete(pkg.name)
  }
}

function gradientFor(pkg) {
  if ((pkg.creatures || []).length && !(pkg.terrariums || []).length) return "from-iolite to-taaffeite"
  if ((pkg.terrariums || []).length) return "from-taaffeite to-iolite"
  if ((pkg.plugins || []).length) return "from-aquamarine to-sapphire"
  if ((pkg.tools || []).length) return "from-sage to-aquamarine"
  return "from-warm-500 to-warm-700"
}
</script>

<style scoped>
/* Tighten Element Plus's default collapse spacing for our denser look. */
.installed-pkg-collapse :deep(.el-collapse-item__header) {
  height: auto;
  padding: 0.4rem 0.6rem;
  line-height: 1.3;
  font-size: var(--kt-fs-caption);
}
.installed-pkg-collapse :deep(.el-collapse-item__title) {
  min-width: 0;
}
.installed-pkg-collapse :deep(.el-collapse-item__content) {
  padding: 0.5rem 1rem 0.75rem 2.5rem;
  font-size: var(--kt-fs-caption);
}
</style>
