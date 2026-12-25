<template>
  <div v-if="notes.length" class="kt-v2 kt-v2-line kt-v2-panel shrink-0 border-b px-4 py-1.5 [@media(pointer:coarse)]:!py-3 flex items-start gap-2.5 kt-text-caption leading-5 text-warm-600 dark:text-warm-400" role="status" data-test="config-notes">
    <span class="i-carbon-information shrink-0 mt-[3px]" />
    <ul v-if="open" class="m-0 p-0 min-w-0 flex-1 list-none space-y-1 max-h-[30vh] overflow-y-auto">
      <li v-for="(line, index) in lines" :key="index" class="break-words" data-test="config-note">{{ line }}</li>
    </ul>
    <button v-else type="button" class="min-w-0 flex-1 truncate border-none bg-transparent p-0 [@media(pointer:coarse)]:py-3 [@media(pointer:coarse)]:-my-3 text-left text-inherit" :title="notes[0].said" data-test="config-note" @click="open = true">{{ sentence(notes[0], withoutFolder(notes[0].said)) }}</button>
    <button v-if="behind.length" type="button" class="kt-tap-around shrink-0 border-none bg-transparent p-0 text-iolite dark:text-iolite-light hover:underline disabled:opacity-60" :disabled="newer.updating" data-test="config-notes-update" @click="newer.update(tr, single)">{{ single ? tr("library.newer.update", { name: single }) : tr("library.updateAll") }}</button>
    <!-- What else can be done about them: `said` is all of them in full. -->
    <slot :said="lines.join('\n')" />
    <button v-if="open || notes.length > 1" type="button" class="kt-tap-around shrink-0 border-none bg-transparent p-0 text-iolite dark:text-iolite-light hover:underline" :aria-expanded="open" data-test="config-notes-more" @click="open = !open">{{ open ? t("configNotes.less") : t("configNotes.more", { n: notes.length - 1 }) }}</button>
    <button type="button" class="kt-tap-around shrink-0 border-none bg-transparent p-0 mt-0.5 text-warm-500 hover:text-warm-700 dark:hover:text-warm-300" :title="t('configNotes.close')" :aria-label="t('configNotes.close')" data-test="config-notes-close" @click="close"><span class="i-carbon-close block kt-text-emphasis" /></button>
  </div>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import { useNewerPackagesStore } from "@/features/catalog/newer/newerPackages"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useConfigNotes } from "@/features/session/model/useConfigNotes"
import { useV2T } from "@/features/session/model/v2Strings"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"
import { listText } from "@/platform/i18n/listText"

/**
 * One quiet line about what the creatures' configs say and KT cannot use: the first
 * note, and all of them when it is opened. In a team it names whose config it is. Packages in
 * them that have a newer version are updated from here.
 */
const NAMES = 3
// The folder of the file that a note begins with.
const FOLDER = /^(?:[A-Za-z]:)?[\\/](?:[^:]*[\\/])?(?=[^\\/:]+\.(?:ya?ml|json|toml): )/

const t = useV2T()
const { t: tr, locale } = useI18n()
const { instance } = useSessionV2()
const { notes, dismiss } = useConfigNotes(instance)
const open = ref(false)
const auth = useAuthStore()
const newer = useNewerPackagesStore()

const named = computed(() => [...new Set(notes.value.map((note) => note.package))].filter(Boolean).sort())
/** The packages in the notes that an update brings forward. */
const behind = computed(() => (auth.mayChangeHost ? named.value.filter((name) => newer.packages.some((one) => one.name === name)) : []))
const single = computed(() => (behind.value.length === 1 ? behind.value[0] : ""))
watch(
  () => named.value.join(),
  (names) => names && newer.load(),
  { immediate: true },
)

const withoutFolder = (said) => said.replace(FOLDER, "")

function sentence({ names }, note) {
  if (instance.value.creatures.length < 2 || !names.length) return note
  const more = names.length - NAMES
  const shown = more > 0 ? [...names.slice(0, NAMES), t("configNotes.more", { n: more })] : names
  return t("configNotes.of", { names: listText(shown, locale.value), note })
}

/** Every note in full; the folder of a file is named with its first one. */
const lines = computed(() => {
  const told = new Set()
  return notes.value.map((note) => {
    const [folder] = note.said.match(FOLDER) || []
    const again = told.has(folder)
    told.add(folder)
    return sentence(note, again ? withoutFolder(note.said) : note.said)
  })
})

function close() {
  dismiss()
  open.value = false
}
</script>
