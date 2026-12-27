<template>
  <div v-if="told || error" class="flex flex-col gap-2 kt-text-body" role="status" data-test="place-check">
    <p v-if="error" class="m-0 text-coral break-words">{{ error }}</p>
    <template v-else-if="told.ok">
      <p class="m-0 flex items-start gap-2 text-[var(--kg-ink-aquamarine,inherit)]" data-test="place-ok"><span class="i-carbon-checkmark-filled mt-0.5 shrink-0 text-aquamarine-shadow dark:text-aquamarine-light" />{{ t(told.about.brought ? "worksAt.ok.brought" : "worksAt.ok", { system: signsShown(told.about.system), user: signsShown(told.about.user) }) }}</p>
      <p v-if="told.about.folder && !told.about.folder.exists" class="m-0 flex flex-wrap items-center gap-2 text-amber-shadow dark:text-amber-light" data-test="place-no-folder">
        <span class="min-w-0 break-words">{{ t("worksAt.noFolder", { path: signsShown(told.about.folder.path) }) }}</span>
        <button type="button" :class="SMALL" :disabled="busy" data-test="place-make-folder" @click="$emit('make-folder', told.about.folder.path)">{{ t("worksAt.makeFolder") }}</button>
      </p>
    </template>
    <template v-else>
      <p class="m-0 flex items-start gap-2 break-words" :class="told.reason.key ? 'text-warm-700 dark:text-warm-200' : 'text-coral-shadow dark:text-coral-light'" data-test="place-why">
        <span class="mt-0.5 shrink-0" :class="told.reason.key ? 'i-carbon-fingerprint-recognition' : 'i-carbon-warning'" /><template v-if="told.reason.key">{{ t("worksAt.meets", { host: signsShown(told.reason.host) }) }}</template
        ><WhyNot v-else :reason="told.reason" :label="told.place.label" />
      </p>
      <template v-if="told.reason.key">
        <code class="font-mono kt-text-code break-all text-warm-700 dark:text-warm-200">{{ signsShown(told.reason.key) }}</code>
        <div>
          <button type="button" class="h-8 [@media(pointer:coarse)]:h-11 px-4 rounded-lg kt-text-body bg-iolite text-white hover:bg-iolite-shadow disabled:opacity-50" :disabled="busy" data-test="place-know-host" @click="$emit('know', told.reason.key)">{{ t("worksAt.knowHost") }}</button>
        </div>
      </template>
      <CommandLine v-else-if="told.reason.do" :command="told.reason.do" />
    </template>
  </div>
</template>

<script setup>
import { signsShown } from "@/design/format/signs"
import CommandLine from "@/features/accounts/hosts/fields/CommandLine.vue"
import WhyNot from "@/features/worksAt/WhyNot.vue"
import { useI18n } from "@/platform/i18n/i18n"

/** What came of trying a place: what it is, or why it does not answer and what helps. */
defineProps({
  told: { type: Object, default: null },
  error: { type: String, default: "" },
  busy: { type: Boolean, default: false },
})
defineEmits(["know", "make-folder"])

const SMALL = "kt-v2-edge kt-v2-panel h-7 [@media(pointer:coarse)]:h-10 px-3 rounded-lg border kt-text-body text-warm-700 dark:text-warm-200 hover:border-iolite/50 disabled:opacity-50"
const { t } = useI18n()
</script>
