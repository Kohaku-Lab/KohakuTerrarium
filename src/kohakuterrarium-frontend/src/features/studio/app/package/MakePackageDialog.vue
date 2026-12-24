<template>
  <div class="kt-v2 fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" data-test="make-package" @pointerdown.self="close">
    <section class="kt-v2-float kt-v2-edge w-[min(560px,100%)] max-h-full rounded-2xl border shadow-2xl flex flex-col overflow-hidden" role="dialog" aria-modal="true" :aria-label="t('studioApp.away.dialog')">
      <h2 class="px-5 pt-4 kt-text-body font-semibold text-warm-800 dark:text-warm-100">{{ made ? t("studioApp.away.done", { name: made.name }) : t("studioApp.away.dialog") }}</h2>

      <div v-if="made" class="px-5 py-4 overflow-y-auto"><PackageAway :root="made.root" :needs="made.needs" :brings="made.brings" /></div>
      <fieldset v-else class="px-5 py-4 flex flex-col gap-4 min-h-0 min-w-0 m-0 border-none overflow-y-auto" :disabled="making">
        <label class="flex flex-col gap-1">
          <span :class="LABEL">{{ t("studioApp.away.name") }}</span>
          <input ref="nameInput" v-model.trim="name" class="kt-v2-edge kt-v2-panel h-8 px-3 rounded-lg border font-mono kt-text-body text-warm-800 dark:text-warm-100 placeholder:text-warm-500 focus:outline-none focus:border-iolite" placeholder="plant-shop" spellcheck="false" data-test="package-name" @keydown.enter="submit" />
          <span v-if="name && !nameOk" class="kt-text-caption text-coral" data-test="package-name-error">{{ t("studioApp.away.nameRule") }}</span>
        </label>

        <LocalPathField v-model="folder" on-node="_host" :label="t('studioApp.away.folder')" :browse-label="t('lab.new.browse')" test-id="package-folder" />

        <div class="flex flex-col gap-1">
          <span :class="LABEL">{{ t("studioApp.away.parts") }}</span>
          <div class="kt-v2-card divide-y divide-[var(--v2-line)] overflow-y-auto max-h-56" data-test="package-parts">
            <label v-for="part in parts" :key="part.path" class="px-3 py-1.5 flex items-center gap-2 kt-text-body text-warm-700 dark:text-warm-200">
              <input v-model="chosen" type="checkbox" :value="part.path" :data-test="`package-part-${part.path}`" />
              <span :class="part.icon" class="text-warm-500 shrink-0" />
              <span class="truncate">{{ part.name }}</span>
              <span v-if="comesWith(part)" class="ml-auto shrink-0 kt-text-caption text-warm-500">{{ t("studioApp.away.comes", { names: comesWith(part) }) }}</span>
            </label>
          </div>
          <span class="kt-text-caption text-warm-500">{{ t("studioApp.away.copyNote") }}</span>
        </div>
      </fieldset>

      <footer class="kt-v2-line shrink-0 border-t px-5 py-3 flex items-center gap-2">
        <span class="flex-1 min-w-0 kt-text-caption text-coral break-words" role="alert" data-test="package-error">{{ error }}</span>
        <button type="button" class="h-8 px-4 rounded-lg kt-text-body text-warm-600 dark:text-warm-300 hover:bg-warm-200/60 dark:hover:bg-warm-800 disabled:opacity-50" :disabled="making" data-test="package-close" @click="close">{{ made ? t("studio.common.close") : t("lab.new.cancel") }}</button>
        <button v-if="made" type="button" :class="PRIMARY" data-test="package-open" @click="open">{{ t("studioApp.away.open") }}</button>
        <button v-else type="button" :class="PRIMARY" :disabled="!canMake" data-test="package-submit" @click="submit">{{ t("studioApp.away.submit") }}</button>
      </footer>
    </section>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from "vue"

import { popupOpen } from "@/design/openPopup"
import LocalPathField from "@/features/session/add/LocalPathField.vue"
import { lastWorkdir } from "@/features/shell/newSession/lastWorkdir"
import { workspaceAPI } from "@/features/studio/api/api"
import PackageAway from "@/features/studio/app/package/PackageAway.vue"
import { packageParts } from "@/features/studio/app/package/packageParts"
import { useStudioWorkspace } from "@/features/studio/app/useStudioWorkspace"
import { configAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"
import { useBackClose } from "@/platform/navigation/useBackClose"

/**
 * Makes a package of the open workspace: its name, where its folder goes, and what goes
 * in. Then it says how the package gets to another computer, and opens it.
 */
const emit = defineEmits(["close"])

const LABEL = "kt-text-body font-medium text-warm-600 dark:text-warm-300"
const PRIMARY = "h-8 px-4 rounded-lg kt-text-body bg-iolite text-white hover:bg-iolite-shadow disabled:opacity-50"
const PACKAGE_NAME = /^[a-z0-9][a-z0-9_-]{0,63}$/

const { t } = useI18n()
const { ws, openWorkspace } = useStudioWorkspace()

const parts = packageParts(ws.summary)
const chosen = ref(parts.filter((part) => ["creatures", "terrariums"].includes(part.kind)).map((part) => part.path))
const name = ref("")
const folder = ref(lastWorkdir("_host"))
const nameInput = ref(null)
const making = ref(false)
const made = ref(null)
const error = ref("")

const nameOk = computed(() => PACKAGE_NAME.test(name.value))
const canMake = computed(() => nameOk.value && !!folder.value.trim() && chosen.value.length > 0 && !making.value)

/** The chosen creatures that bring `part` along without its own tick. */
function comesWith(part) {
  if (chosen.value.includes(part.path)) return ""
  const names = parts.filter((p) => p.kind === "creatures" && chosen.value.includes(p.path)).map((p) => p.name)
  return part.users.filter((user) => names.includes(user)).join(", ")
}

async function submit() {
  if (!canMake.value) return
  making.value = true
  error.value = ""
  try {
    made.value = await workspaceAPI.makePackage({ name: name.value, folder: folder.value.trim(), parts: chosen.value })
  } catch (err) {
    error.value = err?.message || String(err)
  } finally {
    making.value = false
  }
}

async function open() {
  const target = `@${made.value.name}`
  emit("close")
  await openWorkspace(target).catch(() => {})
}

function close() {
  if (!making.value) emit("close")
}
useBackClose(close)

function onKeydown(e) {
  if (e.key !== "Escape" || popupOpen()) return
  e.stopPropagation()
  close()
}

onMounted(async () => {
  window.addEventListener("keydown", onKeydown, true)
  nextTick(() => nameInput.value?.focus())
  if (folder.value) return
  try {
    const info = await configAPI.getServerInfo({ onNode: "_host" })
    folder.value ||= info?.workdir || info?.cwd || ""
  } catch {
    /* the field stays editable */
  }
})
onBeforeUnmount(() => window.removeEventListener("keydown", onKeydown, true))
</script>
