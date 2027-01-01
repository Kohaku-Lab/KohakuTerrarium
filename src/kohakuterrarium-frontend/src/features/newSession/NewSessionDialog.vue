<template>
  <div class="kt-v2 fixed inset-0 z-50 flex items-center justify-center bg-black/40 kt-safe [--kt-safe-pad:1rem]" data-test="new-session" @pointerdown.self="close">
    <section ref="panelEl" class="kt-tap kt-v2-float kt-v2-edge rounded-2xl border shadow-2xl grid overflow-hidden" :class="given ? 'w-[min(480px,100%)] max-h-full grid-cols-[minmax(0,1fr)]' : 'w-[min(860px,100%)] h-[min(640px,100%)] grid-cols-[216px_minmax(0,1fr)] max-sm:grid-cols-1 max-sm:grid-rows-[auto_minmax(0,1fr)]'" role="dialog" aria-modal="true" :aria-label="title">
      <nav v-if="!given" class="kt-v2-panel kt-v2-edge border-r max-sm:border-r-0 max-sm:border-b flex sm:flex-col gap-1 p-3">
        <h2 class="px-2 pb-2 kt-text-body font-semibold text-warm-800 dark:text-warm-100 max-sm:hidden">{{ t("lab.new.title") }}</h2>
        <button v-for="m in MODES" :key="m.id" type="button" class="text-left px-2.5 py-2 rounded-lg flex items-start gap-2.5 max-sm:flex-1" :class="kind === m.id ? 'bg-iolite/12 text-iolite dark:text-iolite-light' : 'text-warm-700 dark:text-warm-200 hover:bg-warm-200/60 dark:hover:bg-warm-800'" :aria-pressed="kind === m.id" :disabled="starting" :data-test="`new-mode-${m.id}`" @click="setMode(m.id)">
          <span :class="m.icon" class="mt-0.5 shrink-0" />
          <span class="min-w-0">
            <span class="block kt-text-body font-medium">{{ t(`lab.new.mode.${m.id}`) }}</span>
            <span class="block kt-text-caption text-warm-500 leading-snug max-sm:hidden">{{ t(`lab.new.mode.${m.id}.hint`) }}</span>
          </span>
        </button>
      </nav>

      <div class="flex flex-col min-h-0">
        <h2 v-if="given" class="shrink-0 px-5 pt-4 kt-text-title font-semibold text-warm-800 dark:text-warm-100 line-clamp-2 [overflow-wrap:anywhere]" :title="title" data-test="new-given">{{ title }}</h2>
        <p v-if="told.description" class="shrink-0 px-5 pt-1 kt-text-body text-warm-600 dark:text-warm-300 [overflow-wrap:anywhere]" data-test="new-description">{{ told.description }}</p>
        <fieldset class="flex-1 min-h-0 overflow-y-auto px-5 py-4 flex flex-col gap-4 border-none m-0 min-w-0" :disabled="starting">
          <label class="flex flex-col gap-1">
            <span class="kt-text-body font-medium text-warm-600 dark:text-warm-300">{{ t("lab.new.name") }}</span>
            <div class="flex items-center gap-2">
              <input v-model="name" :class="INPUT" class="h-9 flex-1 min-w-0 kt-text-body" :aria-label="t('lab.new.name')" :placeholder="namePlaceholder" data-test="new-name" />
              <button v-if="!given" type="button" :class="BUTTON" :title="t('lab.new.reroll')" data-test="new-reroll" @click="rerollName"><span class="i-carbon-shuffle" /></button>
            </div>
          </label>

          <WorksAtField :node="onNode" :place="place" :label="t('worksAt.title')" :disabled="starting" @chosen="workAt" @gone="onNode = ''" @left="$emit('close')" />

          <LocalPathField :model-value="pwd" :label="t('lab.new.pwd')" :placeholder="place ? t('worksAt.folderHome') : /^win/i.test(system) ? 'C:\\Users\\me\\my-project' : '/home/user/my-project'" :browse-label="t('lab.new.browse')" :on-node="filesNode" test-id="new-pwd" :projects="nodeProjects" :project-list-label="t('lab.new.projectList')" @update:model-value="setPwd" />
          <BeginFolder v-if="begin" :practice="begin.practice" :projects="nodeProjects" :picked="pwd" :disabled="starting" @pick="setPwd" />
          <component :is="begin.waiting" v-if="waits" :name="begin.waits" @here="waits = false" @gone="$emit('close')" />
          <PackageTools v-model="packageTools" :tools="packageNames" :disabled="starting" />

          <WakesNext v-if="told.wakes_at" :at="told.wakes_at" />

          <GoneLine v-if="gone" :path="gone" :now="configPath" />
          <div v-if="!given" class="flex flex-col gap-1 h-64 shrink-0">
            <span class="kt-text-body font-medium text-warm-600 dark:text-warm-300">{{ t(kind === "creature" ? "lab.new.config" : "lab.new.recipe") }}</span>
            <ConfigPicker v-model="configPath" :kind="kind" :on-node="onNode" site-required class="flex-1" @left="$emit('close')" />
          </div>
          <LocalPathField v-if="!given" :on-node="onNode" v-model="configPath" :label="t(kind === 'creature' ? 'lab.new.localConfig' : 'lab.new.localRecipe')" :placeholder="kind === 'creature' ? '/path/to/folder · @pkg/creatures/name' : '/path/to/folder · @pkg/terrariums/name'" :browse-label="t('lab.new.browse')" test-id="new-config-path" />

          <div v-if="!silent && !given" class="flex flex-wrap items-center gap-2 kt-text-body">
            <span class="text-warm-500">{{ t("lab.new.openAfter") }}</span>
            <div class="kt-v2-edge flex rounded-lg border overflow-hidden" role="radiogroup" :aria-label="t('lab.new.openAfter')">
              <button v-for="o in OPEN_MODES" :key="o" type="button" role="radio" :aria-checked="attachMode === o" class="h-7 px-3 whitespace-nowrap" :class="attachMode === o ? 'bg-iolite text-white' : 'text-warm-600 dark:text-warm-300 hover:bg-warm-200/60 dark:hover:bg-warm-800'" :data-test="`new-open-${o}`" @click="attachMode = o">{{ t(`lab.new.open.${o}`) }}</button>
            </div>
          </div>
        </fieldset>

        <footer class="kt-v2-line shrink-0 border-t px-5 py-3 flex flex-col gap-2">
          <div v-if="error" class="kt-text-caption text-coral" role="alert" data-test="new-error">{{ error }}</div>
          <div class="flex flex-wrap items-center gap-2">
            <button v-if="!given" type="button" class="kt-text-body whitespace-nowrap text-iolite dark:text-iolite-light hover:underline" data-test="new-history" @click="openHistory">{{ t("lab.new.resumeInstead") }}</button>
            <span class="flex items-center gap-2 ml-auto">
              <span v-if="missing" class="kt-text-caption text-warm-500" data-test="new-missing">{{ missing }}</span>
              <button type="button" class="h-8 px-4 rounded-lg kt-text-body text-warm-600 dark:text-warm-300 hover:bg-warm-200/60 dark:hover:bg-warm-800 disabled:opacity-50" :disabled="starting" @click="close">{{ t("lab.new.cancel") }}</button>
              <button type="button" class="h-8 px-4 rounded-lg kt-text-body bg-iolite text-white hover:bg-iolite-shadow disabled:opacity-50" :disabled="!canSubmit || waits" data-test="new-submit" @click="submit">{{ starting ? t("lab.new.starting") : t("lab.new.start") }}</button>
            </span>
          </div>
        </footer>
      </div>
    </section>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from "vue"

import { useLayer } from "@/design/dom/useLayer"
import BeginFolder from "@/features/newSession/BeginFolder.vue"
import ConfigPicker from "@/features/newSession/ConfigPicker.vue"
import GoneLine from "@/features/newSession/GoneLine.vue"
import LocalPathField from "@/features/newSession/LocalPathField.vue"
import WakesNext from "@/features/newSession/WakesNext.vue"
import { useNewSession } from "@/features/newSession/useNewSession"
import PackageTools from "@/features/worksAt/PackageTools.vue"
import WorksAtField from "@/features/worksAt/WorksAtField.vue"
import { configAPI } from "@/platform/api/api"
import { useBackClose } from "@/platform/navigation/useBackClose"
import { useTabsStore } from "@/state/tabs/tabs"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * The dialog that starts a session: a creature or a terrarium recipe, picked
 * from the catalog or given as a local / @package path, with a name, the
 * machine it runs on and its working directory, which starts as the one last
 * used on that machine. The new session's chat opens; the user may pick
 * Chat + inspector, or nothing to stay where they are.
 * `silent` hides that choice (the graph editor stays in view); with `initialConfig`
 * what to start is given (Studio's Run), and only its name, folder and machine are asked; `initialPwd` with the
 * working directory already chosen (a folder opened from the desktop) on `initialNode`. `started` fires once
 * it runs with `{id, opened}`.
 */
const props = defineProps({
  mode: { type: String, default: "creature" },
  silent: { type: Boolean, default: false },
  initialConfig: { type: String, default: "" },
  initialPwd: { type: String, default: "" },
  initialNode: { type: String, default: "_host" },
  initialName: { type: String, default: "" },
  initialAttachMode: { type: String, default: "chat" },
  begin: { type: Object, default: null },
})
const emit = defineEmits(["close", "started"])

const INPUT = "kt-v2-edge kt-v2-panel px-3 rounded-lg border text-warm-800 dark:text-warm-100 placeholder:text-warm-500 focus:outline-none focus:border-iolite"
const BUTTON = "kt-v2-edge kt-v2-panel h-9 px-3 rounded-lg border kt-text-body text-warm-700 dark:text-warm-200 hover:border-iolite/50 flex items-center gap-1.5"
const MODES = [
  { id: "creature", icon: "i-carbon-bot" },
  { id: "terrarium", icon: "i-carbon-network-4" },
]
const OPEN_MODES = ["none", "chat", "both"]

const { t } = useI18n()
const tabs = useTabsStore()

const given = props.initialConfig
const title = given ? t("lab.new.run", { name: given.split(/[\\/]/).filter(Boolean).pop() }) : t("lab.new.title")
const attachMode = ref(OPEN_MODES.includes(props.initialAttachMode) ? props.initialAttachMode : "chat")
const session = useNewSession({ mode: props.mode, config: props.initialConfig, pwd: props.initialPwd, node: props.initialNode, name: props.initialName, fixed: true, begin: props.begin })
const { mode: kind, name, namePlaceholder, onNode, place, filesNode, workAt, packageNames, packageTools, pwd, nodeProjects, configPath, starting, error, gone, canSubmit, system, setMode, setPwd, rerollName } = session

// The creature comes with a package that KT is still fetching.
const waits = ref(Boolean(props.begin?.waits))
/** Why it cannot start yet. */
const missing = computed(() => {
  if (canSubmit.value || starting.value || configPath.value === gone.value) return ""
  return t(given && !pwd.value.trim() ? "lab.new.pickFolder" : "lab.new.missing")
})

/** What the given one says of itself, and when it wakes by itself. */
const told = ref({})
onMounted(async () => {
  if (given) told.value = await configAPI.beforeStart(given).catch(() => ({}))
})

async function submit() {
  const openMode = props.silent ? "none" : attachMode.value
  const id = await session.start(openMode)
  if (id == null) return
  emit("started", { id, opened: openMode !== "none" })
  emit("close")
}

function openHistory() {
  tabs.openTab({ kind: "saved-sessions", id: "saved-sessions" })
  emit("close")
}

function close() {
  if (!starting.value) emit("close")
}
useBackClose(close)

const panelEl = ref(null)
useLayer(panelEl, { close })
</script>
