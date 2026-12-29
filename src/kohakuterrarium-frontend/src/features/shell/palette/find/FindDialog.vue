<template>
  <LaterDialog v-model="open" :title="t('palette.placeholder')" :show-close="false" :close-on-click-modal="true" width="560px" class="find-dialog" align-center @open-auto-focus="focusAfterTrap" @opened="focusInput">
    <template #header>
      <div class="flex items-center gap-2">
        <span class="i-carbon-search shrink-0 text-warm-500" />
        <input ref="inputEl" v-model="palette.query" class="kt-find-input flex-1 min-w-0 bg-transparent border-none outline-none kt-text-body text-warm-800 dark:text-warm-100 placeholder:text-warm-500" type="text" enterkeyhint="go" autocomplete="off" autocapitalize="off" spellcheck="false" role="combobox" aria-expanded="true" aria-controls="kt-find-list" :aria-activedescendant="shown[highlighted] && `kt-find-${highlighted}`" :aria-label="t('palette.placeholder')" :placeholder="t('palette.placeholder')" data-test="palette-input" @focus="emit('fieldFocused')" @keydown="onKey" />
        <button type="button" class="kt-find-close shrink-0 w-7 h-7 flex items-center justify-center rounded-md text-warm-500 hover:text-warm-800 dark:hover:text-warm-200 hover:bg-warm-200/60 dark:hover:bg-warm-800" :title="t('common.close')" :aria-label="t('common.close')" data-test="palette-close" @click="open = false"><span class="i-carbon-close kt-text-emphasis" /></button>
      </div>
    </template>

    <div id="kt-find-list" ref="listEl" class="kt-find-list overflow-y-auto" role="listbox" :aria-label="t('palette.placeholder')">
      <div v-for="group in groups" :key="group.id" role="group" :aria-label="group.title" :data-test="`find-${group.id}`">
        <div class="px-3 pt-3 pb-1 kt-text-micro text-warm-500 dark:text-warm-400">{{ group.title }}</div>
        <button v-for="entry in group.entries" :id="`kt-find-${placeOf(entry)}`" :key="entry.id" type="button" role="option" tabindex="-1" class="kt-find-row w-full flex items-center gap-3 px-3 py-1.5 text-left rounded-lg text-warm-700 dark:text-warm-200" :class="placeOf(entry) === highlighted ? ['is-chosen', marks && 'bg-iolite/10 dark:bg-iolite/20'] : ''" :aria-selected="placeOf(entry) === highlighted" :data-find="entry.id" @click="commit(entry)" @pointermove="highlighted = placeOf(entry)">
          <EntryIcon :entry="entry" class="w-5 kt-text-emphasis text-warm-500 dark:text-warm-400"><GemFace :look="entry.look" :state="entry.gem" :size="20" class="-mx-0.5" /></EntryIcon>
          <span class="flex-1 min-w-0">
            <span class="flex items-center gap-1.5"
              ><span class="kt-find-label truncate kt-text-body leading-5">{{ entry.label }}</span
              ><span v-if="entry.live" class="w-1.5 h-1.5 shrink-0 rounded-full bg-aquamarine" :title="t('lab.running')" role="img" :aria-label="t('lab.running')"
            /></span>
            <span v-if="entry.description" class="kt-find-about block truncate kt-text-caption leading-4 text-warm-500 dark:text-warm-400">{{ entry.description }}</span>
          </span>
          <kbd v-if="entry.shortcut" class="shrink-0 kt-text-caption font-mono text-warm-500 dark:text-warm-400">{{ entry.shortcut }}</kbd>
        </button>
      </div>
      <p v-if="looking || failed || !shown.length" class="m-0 px-3 py-4 kt-text-caption text-warm-500 dark:text-warm-400" :class="shown.length ? '' : 'text-center'" role="status" data-test="find-note">
        {{ note }}<span v-if="palette.query.trim() && !looking && !failed" class="block mt-1">{{ t("find.covers") }}</span>
      </p>
    </div>
  </LaterDialog>
  <NewSession v-if="starting" @close="starting = false" />
</template>

<script setup>
import { computed, nextTick, ref, watch } from "vue"
import { ElMessage } from "element-plus"

import LaterDialog from "@/design/dialog/LaterDialog.vue"
import GemFace from "@/features/gems/face/GemFace.vue"
import { registerBuiltinSettingsSections } from "@/features/settings/builtinSections"
import NewSession from "@/features/newSession/NewSession.vue"
import EntryIcon from "@/features/find/EntryIcon.vue"
import { useFinds } from "@/features/shell/palette/find/useFinds"
import { usePaletteStore } from "@/state/palette/palette"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useBackClose } from "@/platform/navigation/useBackClose"
import { windowsFollowBack } from "@/platform/navigation/windowBack"
import { useShellKind } from "@/platform/device/useShellKind"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/settingsTexts"

/** The one search of the shell: sessions, pearls, Gems, pages, settings and commands under one field, chosen by touch, pointer or keyboard. */
const emit = defineEmits(["fieldFocused"])
registerBuiltinSettingsSections()
const palette = usePaletteStore()
const { t } = useI18n()
const { compact } = useShellKind()

const starting = ref(false)
const { groups, looking, failed } = useFinds(() => (starting.value = true))
const shown = computed(() => groups.value.flatMap((group) => group.entries))
const places = computed(() => new Map(shown.value.map((entry, at) => [entry.id, at])))
const placeOf = (entry) => places.value.get(entry.id)
const note = computed(() => {
  if (looking.value) return t("find.looking")
  return t(failed.value ? "find.failed" : "palette.noMatch")
})

const open = computed({
  get: () => palette.open,
  set: (value) => (value ? palette.openPalette(palette.query) : palette.closePalette()),
})
const highlighted = ref(0)
// On a phone the marked row is what the Go key opens, which is of use once something is typed.
const marks = computed(() => !compact.value || Boolean(palette.query))
const inputEl = ref(null)
const listEl = ref(null)

// What comes later is added below: only another question moves the choice to the top.
watch(
  () => [palette.query, palette.open],
  () => {
    highlighted.value = 0
    if (listEl.value) listEl.value.scrollTop = 0
  },
)

function commit(entry) {
  open.value = false
  Promise.resolve()
    .then(entry.run)
    .catch((err) => ElMessage.error(apiErrorDetail(err)))
}

async function move(by) {
  const count = shown.value.length
  if (!count) return
  highlighted.value = (highlighted.value + by + count) % count
  await nextTick()
  listEl.value?.querySelector(".is-chosen")?.scrollIntoView?.({ block: "nearest" })
}

function onKey(event) {
  // A key that chooses among the characters of an input method is not ours.
  if (event.isComposing) return
  if (event.key === "ArrowDown") move(1)
  else if (event.key === "ArrowUp") move(-1)
  else if (event.key === "Enter") shown.value[highlighted.value] && commit(shown.value[highlighted.value])
  else if (event.key === "Escape") open.value = false
  else return
  event.preventDefault()
}

// In a browser Back closes every dialog already.
useBackClose(
  () => (open.value = false),
  () => palette.open && !windowsFollowBack(),
)

function focusInput() {
  inputEl.value?.focus()
}

// Runs once the dialog's focus trap has focused the dialog itself.
function focusAfterTrap() {
  setTimeout(focusInput, 0)
}
</script>

<style>
/* No buttons below: the list goes on to the edge. */
.find-dialog.el-dialog {
  padding-bottom: 0;
}
.find-dialog .el-dialog__header {
  padding: 12px 16px 10px;
  border-bottom: 1px solid var(--el-border-color-lighter);
  margin: 0;
}
.find-dialog .el-dialog__body {
  padding: 4px 8px 8px;
}
.find-dialog .kt-find-list {
  height: min(26rem, 60vh);
}
/* The width at which a dialog fills the screen (style.css). */
@media (max-width: 767px), (pointer: coarse) and (max-height: 480px) {
  .find-dialog .el-dialog__body {
    max-height: calc(100dvh - 72px - env(safe-area-inset-top) - var(--kt-keyboard, 0px));
    padding-bottom: calc(16px + env(safe-area-inset-bottom));
  }
  .find-dialog .kt-find-list {
    height: auto;
  }
  .find-dialog .kt-find-row {
    min-height: 52px;
  }
  .find-dialog .kt-find-label {
    font-size: var(--kt-fs-emphasis);
    line-height: 21px;
  }
  .find-dialog .kt-find-about {
    font-size: var(--kt-fs-body);
    line-height: 18px;
  }
  /* iOS zooms into a field with smaller letters. */
  .find-dialog .kt-find-input {
    font-size: var(--kt-fs-emphasis);
    height: 32px;
  }
}
/* No room for two margins side by side. */
@media (max-width: 299px) {
  .find-dialog :is(.el-dialog__header, .el-dialog__body) {
    padding-inline: 0;
  }
}
@media (pointer: coarse) {
  .find-dialog .kt-find-list {
    max-height: calc(100dvh - var(--kt-keyboard, 0px) - 90px);
  }
  .find-dialog .kt-find-close {
    width: 44px;
    height: 44px;
    margin: -6px -10px -6px 0;
  }
  .find-dialog .kt-find-row {
    min-height: 48px;
  }
}
</style>
