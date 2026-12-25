<template>
  <div v-if="guards.length || parts.length" class="kt-v2 kt-v2-panel shrink-0" data-test="standing-notes">
    <div v-for="guard in guards" :key="`${guard.creatureId}:${guard.within}:${guard.plugin}`" class="kt-v2-line border-b px-4 py-2 [@media(pointer:coarse)]:!py-3 flex items-start gap-2.5 kt-text-body leading-5" role="alert" data-test="standing-guard">
      <span class="i-carbon-warning-alt shrink-0 mt-0.5 text-coral-shadow dark:text-coral-light" />
      <div class="min-w-0 flex-1 break-words text-warm-700 dark:text-warm-200">
        <p class="m-0">{{ failed(guard) }}</p>
        <p class="m-0 mt-0.5 font-mono kt-text-caption text-warm-600 dark:text-warm-400 max-h-[20vh] overflow-y-auto">{{ inPageLanguage(guard, "error") }}</p>
        <p v-if="guard.within || guard.locked" class="m-0 mt-0.5 kt-text-caption text-warm-600 dark:text-warm-400">{{ guard.within ? t("standing.within", { agent: guard.within }) : t("standing.locked", { setting: UNLOCK }) }}</p>
      </div>
      <button v-if="!guard.within && !guard.locked" type="button" :class="ACT" :disabled="busy" data-test="standing-off" @click="switchOff(guard)">{{ t("standing.off") }}</button>
    </div>
    <div v-if="parts.length" class="kt-v2-line border-b px-4 py-2 [@media(pointer:coarse)]:!py-3 flex items-start gap-2.5 kt-text-body leading-5" role="status" data-test="standing-left-out">
      <span class="i-carbon-warning-alt shrink-0 mt-0.5 text-amber-shadow dark:text-amber" />
      <div class="min-w-0 flex-1 text-warm-700 dark:text-warm-200">
        <p class="m-0 break-words">{{ t("standing.elsewhere") }}</p>
        <ul v-if="!folded" class="m-0 mt-1 p-0 list-none space-y-0.5 max-h-[30vh] overflow-y-auto kt-text-caption">
          <li v-for="part in parts" :key="`${part.kind}:${part.name}:${part.runs}`" class="break-words" data-test="standing-part">
            {{ named(part) }} <span class="font-mono text-warm-600 dark:text-warm-400 break-all">{{ part.runs }}</span>
          </li>
        </ul>
        <button type="button" class="kt-tap-around mt-1 border-none bg-transparent p-0 kt-text-caption text-iolite dark:text-iolite-light hover:underline" :aria-expanded="!folded" data-test="standing-fold" @click="fold">{{ folded ? t("standing.show", { n: parts.length }) : t("standing.hide") }}</button>
      </div>
      <button type="button" :class="ACT" :disabled="busy" :title="t('standing.useAllHint')" data-test="standing-use-all" @click="useAll">{{ using ? t("standing.using") : t("standing.useAll") }}</button>
    </div>
    <p v-if="error" class="kt-v2-line m-0 border-b px-4 py-1.5 kt-text-caption text-coral-shadow dark:text-coral-light" role="alert" data-test="standing-error">{{ error }}</p>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useStanding } from "@/features/session/model/useStanding"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { moduleAPI, sessionAPI } from "@/platform/api/api"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { inPageLanguage } from "@/platform/api/said"

/**
 * What stands over the creatures of a session until the user acts: a plugin that guards calls
 * and fails, with the switch for it; and what the file of a session from elsewhere names and KT
 * did not use, with one press for all of it.
 */
const UNLOCK = "KT_SANDBOX_ALLOW_UNLOCK=1"
const ACT = "kt-tap-around shrink-0 px-2.5 py-0.5 rounded-md border-none bg-iolite text-white kt-text-body font-medium hover:bg-iolite-shadow disabled:opacity-60"

const t = useV2T()
const ctx = useSessionV2()
const { guards, parts, folded, fold } = useStanding(ctx.instance)
const busy = ref(false)
const using = ref(false)
const error = ref("")

function failed({ plugin, name }) {
  const said = t("standing.failed", { plugin })
  return ctx.instance.value.creatures.length > 1 ? `${name}: ${said}` : said
}

function named({ kind, name }) {
  const keys = [`standing.kind.${kind}.${name}`, `standing.kind.${kind}`]
  const key = keys.find((one) => t(one) !== one)
  return key ? t(key, { name }) : name
}

async function act(work) {
  busy.value = true
  error.value = ""
  try {
    await work()
    await ctx.refresh()
  } catch (err) {
    error.value = apiErrorDetail(err)
  } finally {
    busy.value = false
  }
}

const switchOff = ({ creatureId, plugin }) => act(() => moduleAPI.toggle(ctx.instance.value.id, creatureId, "plugin", plugin, false))

async function useAll() {
  using.value = true
  await act(() => sessionAPI.useAllParts(ctx.instance.value.id))
  using.value = false
}
</script>
