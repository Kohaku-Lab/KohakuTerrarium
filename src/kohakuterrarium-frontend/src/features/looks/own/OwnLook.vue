<template>
  <el-dialog class="kt-v2" :model-value="true" :title="t('gems.look.title')" width="min(47rem, calc(100vw - 1.5rem))" align-center append-to-body :close-on-click-modal="false" @close="$emit('close')">
    <div class="own-look kt-tap overflow-y-auto overscroll-contain" data-test="own-look">
      <div class="own-look__side flex flex-col gap-4">
        <LookPreview :look="maker.look.value" :class="{ 'max-sm:hidden': !maker.look.value }" />
        <label class="flex flex-col gap-1.5">
          <span :class="LABEL">{{ t("gems.look.name") }}</span>
          <el-input v-model="maker.name.value" :maxlength="limits.name_chars" data-test="look-name" />
        </label>
      </div>
      <div class="flex flex-col gap-3 min-w-0">
        <p class="m-0 kt-text-body text-warm-700 dark:text-warm-300">{{ t("gems.look.intro") }}</p>
        <div class="flex flex-wrap items-center gap-2">
          <KButton icon="i-carbon-document-import" :disabled="busy" data-test="look-zip" @click="zip.click()">{{ t(maker.reading.value === "zip" ? "gems.look.reading" : "gems.look.zip") }}</KButton>
          <a :href="example" download="kt-look-example.zip" class="kt-text-caption" :class="LINK" data-test="look-example">{{ t("gems.look.example") }}</a>
          <input ref="zip" type="file" class="hidden" accept=".zip,application/zip" data-test="look-zip-file" @change="zipChosen" />
        </div>
        <p v-if="maker.zipFault.value" class="m-0 kt-text-body text-coral-shadow dark:text-coral-light break-words" role="alert" data-test="look-zip-fault">{{ faultText(t, maker.zipFault.value) }}</p>
        <p v-if="unused.length" class="m-0 kt-text-caption text-warm-600 dark:text-warm-400 break-words" data-test="look-unused">{{ t("gems.look.unused", { names: unused.join(", ") }) }}</p>
        <ul class="m-0 p-0 list-none">
          <PartRow v-for="part in PARTS" :key="part" :part="part" :one="maker.parts.value[part]" :needed="NEEDED.includes(part)" :reading="maker.reading.value === part" :busy="busy" @take="maker.take(part, $event)" @drop="maker.drop(part)" />
        </ul>
        <section class="flex flex-col gap-2" data-test="look-acts">
          <div class="flex items-start gap-3">
            <div class="flex-1 min-w-0">
              <h3 class="m-0 kt-text-body font-medium text-warm-800 dark:text-warm-100">{{ t("gems.look.acts") }}</h3>
              <p class="m-0 kt-text-caption text-warm-600 dark:text-warm-400">{{ t("gems.look.acts.about") }}</p>
            </div>
            <KButton class="kt-tap-around" :disabled="busy" data-test="look-add-acts" @click="more.click()">{{ t(maker.reading.value === "act" ? "gems.look.reading" : "gems.look.acts.add") }}</KButton>
            <input ref="more" type="file" multiple class="hidden" accept=".png,.apng,.webp,.gif,image/png,image/webp,image/gif" data-test="look-act-files" @change="actsChosen" />
          </div>
          <ul v-if="maker.acts.value.length" class="m-0 p-0 list-none">
            <li v-for="[part, one] in maker.acts.value" :key="part" class="flex items-center gap-2 py-1" :data-test="`look-${part}`">
              <img v-if="maker.look.value?.files[part] && maker.look.value.loops[part]?.ms.length === 1" :src="maker.look.value.files[part]" alt="" class="w-9 h-9 object-contain shrink-0" />
              <span v-else class="w-9 h-9 shrink-0 flex items-center justify-center text-warm-600 dark:text-warm-400" :class="one.fault ? 'i-carbon-warning-alt text-coral scale-50' : 'i-carbon-image scale-50'" />
              <span class="flex-1 min-w-0">
                <span class="block truncate kt-text-body text-warm-800 dark:text-warm-100">{{ one.title || one.file }}</span>
                <span v-if="one.fault" class="block kt-text-caption text-coral-shadow dark:text-coral-light break-words" role="alert">{{ faultText(t, one.fault) }}</span>
                <span v-for="note in one.notes" :key="note" class="block kt-text-caption text-amber-shadow dark:text-amber-light">{{ t(`gems.look.note.${note}`) }}</span>
              </span>
              <KButton variant="ghost" icon="i-carbon-close" class="kt-tap-around" :disabled="busy" :aria-label="t('gems.look.takeOut', { part: one.title || one.file })" :title="t('gems.look.takeOut', { part: one.title || one.file })" @click="maker.drop(part)" />
            </li>
          </ul>
        </section>
        <div class="flex flex-col gap-1.5 kt-text-caption text-warm-600 dark:text-warm-400" data-test="look-format">
          <p class="m-0">{{ t("gems.look.format") }}</p>
          <p class="m-0">{{ t("gems.look.canvas") }}</p>
          <p class="m-0">{{ t("gems.look.limits", { mb: limits.picture_bytes / MEGA, side: limits.side, frames: limits.frames }) }}</p>
          <p class="m-0">
            {{ t("gems.look.names") }}
            <template v-for="(file, at) in Object.values(FILE_NAMES)" :key="file"
              ><code class="rounded px-1 bg-warm-200/70 dark:bg-warm-800">{{ file }}</code
              >{{ at < PARTS.length - 1 ? ", " : "" }}</template
            >
          </p>
        </div>
      </div>
    </div>
    <template #footer>
      <div class="flex items-center gap-2">
        <p class="m-0 flex-1 min-w-0 text-left kt-text-caption" :class="maker.error.value ? 'text-coral-shadow dark:text-coral-light' : 'text-warm-600 dark:text-warm-400'" :role="maker.error.value ? 'alert' : undefined" data-test="look-state">{{ maker.error.value || stillNeeded }}</p>
        <KButton @click="$emit('close')">{{ t("common.cancel") }}</KButton>
        <KButton variant="primary" :disabled="!maker.canKeep.value" data-test="look-keep" @click="keep">{{ t("gems.look.use") }}</KButton>
      </div>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, ref } from "vue"
import { ElDialog, ElInput } from "element-plus"

import KButton from "@/design/ActionButton.vue"
import { LABEL, LINK } from "@/features/gems/setup/words"
import example from "@/features/looks/own/example/kt-look-example.zip?url&no-inline"
import { faultText } from "@/features/looks/own/faultText"
import LookPreview from "@/features/looks/own/LookPreview.vue"
import PartRow from "@/features/looks/own/PartRow.vue"
import { FILE_NAMES, NEEDED, PARTS, useMaker } from "@/features/looks/own/useMaker"
import { madeLimits } from "@/features/looks/store/madeLooks"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/gemsTexts"

/** Makes a look of pictures the user has: from a zip file or one by one, shown before it is taken. */
const emit = defineEmits(["made", "close"])
const { t } = useI18n()
const MEGA = 1024 * 1024

const maker = useMaker()
const zip = ref(null)
const more = ref(null)
const limits = computed(() => madeLimits() || {})
const busy = computed(() => !!maker.reading.value || maker.keeping.value)
const unused = computed(() => maker.draft.value?.unused || [])
const stillNeeded = computed(() => {
  if (maker.reading.value) return t("gems.look.reading")
  const lacks = maker.missing.value.map((part) => t(`gems.look.part.${part}`))
  if (!lacks.length && !maker.name.value.trim()) lacks.push(t("gems.look.name"))
  return lacks.length ? t("gems.look.missing", { parts: lacks.join(", ") }) : ""
})

function zipChosen(event) {
  const [file] = event.target.files
  event.target.value = ""
  if (file) maker.takeZip(file)
}

function actsChosen(event) {
  const files = [...event.target.files]
  event.target.value = ""
  maker.takeActs(files)
}

async function keep() {
  const id = await maker.keep()
  if (id) emit("made", id)
}
</script>

<style scoped>
.own-look {
  display: grid;
  grid-template-columns: 15rem minmax(0, 1fr);
  gap: 1.5rem;
  max-height: 68vh;
}
.own-look__side {
  position: sticky;
  top: 0;
  align-self: start;
}
@media (max-width: 640px) {
  .own-look {
    grid-template-columns: minmax(0, 1fr);
    gap: 1rem;
    max-height: calc(100dvh - 9.5rem);
  }
  .own-look__side {
    position: static;
  }
}
</style>
