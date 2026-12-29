<template>
  <div class="kt-tap kt-v2 kt-v2-canvas h-full flex flex-col overflow-hidden" data-test="gem-setup">
    <div :key="step" class="flex-1 min-h-0 overflow-y-auto overscroll-contain" data-test="gem-step">
      <div class="max-w-xl mx-auto px-4 sm:px-6 py-6 flex flex-col gap-5">
        <header class="flex items-center gap-4">
          <GemFace class="text-warm-500" :look="draft.look" :size="isCompact ? 64 : 84" :figure="isCompact ? 72 : 104" state="waiting" />
          <div class="min-w-0">
            <h1 class="m-0 kt-text-title font-semibold text-warm-800 dark:text-warm-100">{{ t(`gems.setup.step${step + 1}`) }}</h1>
            <p class="m-0 mt-1 kt-text-body text-warm-600 dark:text-warm-400">{{ about }}</p>
          </div>
        </header>
        <ol class="m-0 p-0 list-none flex gap-1.5" :aria-label="t('gems.setup.steps')">
          <li v-for="n in STEPS" :key="n" class="flex-1">
            <button type="button" class="kt-tap-around block w-full h-1.5 rounded-full" :class="n - 1 <= step ? 'bg-iolite-mark' : 'bg-warm-300 dark:bg-warm-700'" :aria-label="t(`gems.setup.step${n}`)" :aria-current="n - 1 === step ? 'step' : undefined" :data-test="`gem-step-${n}`" @click="step = n - 1" />
          </li>
        </ol>
        <OnPhone />
        <template v-if="step === 0">
          <ModelPart v-if="known.standard && !choices.standard" v-model:draft="draft" :models="choices.models" />
          <WhoPart v-model:draft="draft" />
        </template>
        <template v-else-if="step === 1">
          <WishPart v-model:draft="draft" />
          <MemoryPart v-model:draft="draft" :memory="choices.memory" />
          <LoadingLine v-if="!known.options" />
          <RhythmPart v-else v-model:draft="draft" :slots="choices.slots" />
          <ScreensPart v-model:draft="draft" />
          <details class="group">
            <summary class="kt-tap-around list-none cursor-pointer flex items-center gap-1.5" :class="LABEL" data-test="gem-more"><span class="i-carbon-chevron-right shrink-0 text-warm-500 group-open:rotate-90" />{{ t("gems.setup.more") }}</summary>
            <div class="pt-4 flex flex-col gap-5">
              <ModelPart v-if="choices.standard" v-model:draft="draft" :models="choices.models" :standard="choices.standard" />
              <FoldersPart v-model:draft="draft" :projects="choices.projects" :known="known.projects" />
              <p v-if="known.options" class="m-0" :class="HINT" data-test="gem-reach">{{ t(reachText(choices.everywhere)) }}</p>
              <IdeasPart v-if="known.options" v-model:draft="draft" :git="choices.git" />
            </div>
          </details>
        </template>
        <TellPart v-else v-model:draft="draft" v-model:chat="wantsChat" v-model:with-computer="withComputer" asks-for-chat />
        <button v-if="step === 0" type="button" class="kt-tap-around self-start text-left kt-text-body text-iolite dark:text-iolite-light hover:underline" data-test="gem-invite-agent" @click="openConnect('manage')">{{ t("programs.title") }}</button>
        <p v-if="error" class="m-0 kt-text-body text-coral-shadow dark:text-coral-light break-words" role="alert">{{ error }}</p>
      </div>
    </div>
    <footer class="kt-v2-chrome kt-v2-edge shrink-0 border-t">
      <div class="max-w-xl mx-auto px-4 sm:px-6 py-2.5 flex flex-wrap items-center gap-2">
        <button v-if="step" type="button" :class="QUIET" data-test="gem-back" @click="step -= 1">{{ t("common.back") }}</button>
        <span class="flex-1 max-md:order-first max-md:basis-full kt-text-caption text-warm-600 dark:text-warm-400"
          >{{ t("gems.setup.startHint") }}<template v-if="bringsMemory"> <WholeWords :text="t('gems.setup.startInstalls')" /></template
        ></span>
        <span class="flex-1 md:hidden" />
        <template v-if="step < STEPS - 1">
          <button type="button" :class="QUIET" :disabled="!canStart" data-test="gem-start-now" @click="start">{{ t("gems.setup.startNow") }}</button>
          <button type="button" :class="MAIN" data-test="gem-next" @click="step += 1">{{ t("gems.setup.next") }}</button>
        </template>
        <button v-else type="button" :class="MAIN" :disabled="!canStart" data-test="gem-start" @click="start">{{ t(starting ? "gems.setup.starting" : "gems.setup.start") }}</button>
      </div>
    </footer>
  </div>
</template>

<script setup>
import { computed, ref, toRefs, watch } from "vue"
import { ElMessage } from "element-plus"

import { useDensity } from "@/platform/device/useDensity"
import { gemsAPI } from "@/state/gems/api"
import LoadingLine from "@/design/LoadingLine.vue"
import WholeWords from "@/design/WholeWords"
import GemFace from "@/features/gems/face/GemFace.vue"
import { canSend, emptyDraft } from "@/features/gems/model/draft"
import MemoryPart from "@/features/gems/setup/MemoryPart.vue"
import ModelPart from "@/features/gems/setup/ModelPart.vue"
import RhythmPart from "@/features/gems/setup/RhythmPart.vue"
import ScreensPart from "@/features/gems/setup/ScreensPart.vue"
import WhoPart from "@/features/gems/setup/WhoPart.vue"
import WishPart from "@/features/gems/setup/WishPart.vue"
import FoldersPart from "@/features/gems/setup/more/FoldersPart.vue"
import IdeasPart from "@/features/gems/setup/more/IdeasPart.vue"
import { useChoices } from "@/features/gems/setup/useChoices"
import { reachText } from "@/features/gems/setup/reach"
import OnPhone from "@/features/gems/stay/OnPhone.vue"
import { HINT, LABEL } from "@/design/settings/formText"
import { NEW_GEM, useGemsStore } from "@/state/gems/gems"
import TellPart from "@/features/gems/tell/TellPart.vue"
import { useServerStartStore } from "@/features/settings/startup/serverStart"
import { useAuthStore } from "@/platform/hosts/auth"
import { useHostsStore } from "@/platform/hosts/hosts"
import { openConnect } from "@/state/connect/openConnect"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { setAutostart } from "@/platform/desktop/hostBridge"
import { patchShellSetting } from "@/platform/desktop/useShellSettings"
import { useI18n } from "@/platform/i18n/i18n"

/** A new Gem in three small steps, each filled in already: it can start from any of them. The rest is in its settings. */
// `made` brings the Gem, and whether the user wants to connect a chat app now.
const emit = defineEmits(["made"])

const STEPS = 3
const BUTTON = "h-9 px-4 rounded-lg kt-text-body font-medium whitespace-nowrap disabled:opacity-50"
const MAIN = `${BUTTON} bg-iolite text-white hover:bg-iolite-shadow`
const QUIET = `${BUTTON} text-warm-700 dark:text-warm-200 hover:bg-warm-300/50 dark:hover:bg-warm-700/50`

const { t } = useI18n()
const { isCompact } = useDensity()
const { choices, known } = useChoices()
const gems = useGemsStore()
const host = useHostsStore().activeHostId
// Leaving the page, to connect a model for example, keeps what is filled in.
if (gems.begun?.host !== host)
  gems.begun = {
    host,
    step: 0,
    draft: emptyDraft(gems.gems.map((gem) => gem.name)),
    wantsChat: false,
    withComputer: false,
  }
const serverStart = useServerStartStore()
const auth = useAuthStore()
const { step, draft, wantsChat, withComputer } = toRefs(gems.begun)
watch(
  () => gems.beginChat,
  (asked) => {
    if (asked !== NEW_GEM) return
    gems.beginChat = ""
    wantsChat.value = true
  },
  { immediate: true },
)
const starting = ref(false)
const error = ref("")
const canStart = computed(() => !starting.value && canSend(draft.value))
/** Whether starting from the first step installs a package that only the next step speaks of. */
const bringsMemory = computed(() => step.value === 0 && choices.memory === "missing" && draft.value.settings.remembers && auth.mayChangeHost)
const about = computed(() => t(`gems.setup.step${step.value + 1}About`))

/** Have the server or the desktop app start at login; without that the Gem lives all the same. */
async function startWithComputer() {
  if (serverStart.canOffer) await serverStart.change(true).catch((err) => ElMessage.error(apiErrorDetail(err)))
  else if (await setAutostart(true)) await patchShellSetting({ startHidden: true })
}

async function start() {
  starting.value = true
  error.value = ""
  try {
    const made = await gemsAPI.create(draft.value)
    if (withComputer.value) await startWithComputer()
    gems.begun = null
    emit("made", made, wantsChat.value)
  } catch (err) {
    error.value = apiErrorDetail(err)
  } finally {
    starting.value = false
  }
}
</script>
