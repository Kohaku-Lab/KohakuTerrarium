<template>
  <div class="fixed inset-0 z-[2000] flex items-center justify-center bg-black/40 kt-safe [--kt-safe-pad:1rem] max-sm:[--kt-safe-pad:0px]" data-test="add-dialog" @pointerdown.self="close">
    <section ref="panelEl" class="kt-tap kt-v2-float kt-v2-edge w-[min(900px,100%)] h-[min(680px,100%)] max-sm:h-full rounded-2xl max-sm:rounded-none border shadow-2xl grid grid-cols-[210px_minmax(0,1fr)] grid-rows-[minmax(0,1fr)] max-sm:grid-cols-1 max-sm:grid-rows-[auto_minmax(0,1fr)] overflow-hidden" role="dialog" aria-modal="true" :aria-label="t('add.title')">
      <nav ref="kindsEl" :aria-label="t('add.title')" class="kt-v2-panel kt-v2-edge border-r max-sm:border-r-0 max-sm:border-b flex flex-col overflow-y-auto max-sm:flex-row max-sm:overflow-x-auto scrollbar-none gap-1 p-3 max-sm:p-2" @wheel="wheelAlong">
        <h2 class="px-2 pb-2 kt-text-body font-semibold text-warm-800 dark:text-warm-100 max-sm:hidden">{{ t("add.title") }}</h2>
        <button v-for="k in ADD_KINDS" :key="k.id" type="button" class="shrink-0 text-left px-2.5 py-2 max-sm:min-h-11 rounded-lg flex items-start max-sm:items-center gap-2.5 disabled:cursor-not-allowed" :class="form.kind === k.id ? 'bg-iolite/12 text-iolite dark:text-iolite-light' : 'text-warm-700 dark:text-warm-200 hover:bg-warm-200/60 dark:hover:bg-warm-800'" :aria-pressed="form.kind === k.id" :disabled="busy || !!resume" :data-test="`add-kind-${k.id}`" @click="setKind(k.id)">
          <span :class="k.icon" class="mt-0.5 shrink-0" />
          <span class="min-w-0">
            <span class="block kt-text-body font-medium">{{ t(`add.kind.${k.id}`) }}</span>
            <span class="block kt-text-caption text-warm-500 leading-snug max-sm:hidden">{{ t(`add.kind.${k.id}.hint`) }}</span>
          </span>
        </button>
      </nav>

      <div class="flex flex-col min-h-0">
        <div v-if="form.kind === 'guest'" class="flex-1 min-h-0 overflow-y-auto px-5 py-4"><ConnectPanel :session-id="ctx.sessionId.value" @added="joined" @changed="ctx.refresh()" @opened="close" @talk="talkTo" @removed="(guest) => ctx.leaveConversation(guest.name)" /></div>
        <fieldset v-else class="flex-1 min-h-0 overflow-y-auto px-5 py-4 flex flex-col gap-4 border-none m-0 min-w-0" :disabled="busy || !!resume">
          <template v-if="form.kind === 'creature' || form.kind === 'inline'">
            <label class="flex flex-col gap-1">
              <span class="kt-text-body font-medium text-warm-600 dark:text-warm-300">{{ t("add.name") }}</span>
              <input v-model="form.name" :class="INPUT" class="h-9 kt-text-body" :placeholder="t('add.namePlaceholder')" data-test="add-name" />
              <span v-if="shown.name" class="kt-text-caption text-coral">{{ t(errors.name) }}</span>
            </label>

            <template v-if="form.kind === 'creature'">
              <div class="flex flex-col gap-1 h-56">
                <span class="kt-text-body font-medium text-warm-600 dark:text-warm-300">{{ t("add.config") }}</span>
                <ConfigPicker v-model="form.configPath" kind="creature" :on-node="form.machine || home" class="flex-1" @left="close" @picked="(row) => suggestFrom(row.name)" />
              </div>
              <span v-if="shown.config" class="-mt-3 kt-text-caption text-coral">{{ t(errors.config) }}</span>
            </template>

            <div v-else class="flex flex-col gap-1">
              <div class="flex items-center gap-2">
                <span class="kt-text-body font-medium text-warm-600 dark:text-warm-300">{{ t("add.yaml") }}</span>
                <span class="flex-1" />
                <button type="button" :class="BUTTON" data-test="add-import" @click="fileInput?.click()"><span class="i-carbon-document-import" />{{ t("add.importFile") }}</button>
                <input ref="fileInput" type="file" accept=".yaml,.yml,.json,.txt" class="hidden" data-test="add-import-input" @change="importFile" />
              </div>
              <textarea v-model="form.configYaml" :aria-label="t('add.yaml')" rows="9" spellcheck="false" :class="INPUT" class="py-2 font-mono kt-text-code leading-relaxed" :placeholder="YAML_SAMPLE" data-test="add-yaml" />
              <span class="kt-text-caption text-warm-500">{{ importedFrom ? t("add.importedFrom", { file: importedFrom }) : t("add.yamlHint") }}</span>
              <span v-if="importError" class="kt-text-caption text-coral">{{ importError }}</span>
              <span v-if="shown.config" class="kt-text-caption text-coral">{{ t(errors.config) }}</span>
            </div>

            <WiringPart v-model:listen="form.listen" v-model:send="form.send" v-model:new-channels="form.newChannels" v-model:output-to="form.outputTo" v-model:inputs-from="form.inputsFrom" :kind="form.kind" :creatures="creatures" :channels="existingChannels" :errors="wiringErrors" />
            <details v-if="form.kind === 'creature'" :open="!!(form.machine || form.place || shown.pwd)">
              <FoldSummary class="kt-text-body pl-1.5 !gap-2" data-test="add-more">{{ t("add.more") }}</FoldSummary>
              <div class="pt-3 flex flex-col gap-4">
                <WorksAtField :node="form.machine || home" :place="form.place" :label="it('worksAt.title')" :disabled="busy" @chosen="workAt" @left="close" />
                <div v-if="form.machine || form.place" class="flex flex-col gap-1">
                  <LocalPathField v-model="form.pwd" :label="t('add.pwd')" :placeholder="form.place ? it('worksAt.folderHome') : ''" :browse-label="t('add.browse')" :on-node="filesNode" test-id="add-pwd" />
                  <span v-if="shown.pwd" class="kt-text-caption text-coral">{{ t(errors.pwd) }}</span>
                </div>
                <PackageTools v-model="packageTools" :tools="packageNames" :disabled="busy" />
                <LocalPathField v-model="form.configPath" :label="t('add.localPath')" :placeholder="t('add.localPathPlaceholder')" :browse-label="t('add.browse')" :on-node="form.machine || home" test-id="add-path" @picked="suggestFrom" />
              </div>
            </details>
          </template>

          <template v-else-if="form.kind === 'terrarium'">
            <p class="kt-text-caption text-warm-500">{{ t("add.recipeHint") }}</p>
            <div class="flex flex-col gap-1 h-72">
              <span class="kt-text-body font-medium text-warm-600 dark:text-warm-300">{{ t("add.recipe") }}</span>
              <ConfigPicker v-model="form.recipePath" kind="terrarium" class="flex-1" @left="close" />
            </div>
            <LocalPathField v-model="form.recipePath" :on-node="home" :label="t('add.localRecipe')" :placeholder="t('add.localRecipePlaceholder')" :browse-label="t('add.browse')" test-id="add-recipe-path" />
            <span v-if="shown.config" class="-mt-3 kt-text-caption text-coral">{{ t(errors.config) }}</span>
          </template>

          <template v-else>
            <label class="flex flex-col gap-1">
              <span class="kt-text-body font-medium text-warm-600 dark:text-warm-300">{{ t("add.name") }}</span>
              <input v-model="form.name" :class="INPUT" class="h-9 kt-text-body" :placeholder="t('add.channelPlaceholder')" data-test="add-name" />
              <span v-if="shown.name" class="kt-text-caption text-coral">{{ t(errors.name) }}</span>
            </label>
            <label class="flex flex-col gap-1">
              <span class="kt-text-body font-medium text-warm-600 dark:text-warm-300">{{ t("add.description") }}</span>
              <input v-model="form.description" :class="INPUT" class="h-9 kt-text-body" />
            </label>
            <div class="grid grid-cols-[150px_minmax(0,1fr)] max-sm:grid-cols-1 gap-x-3 gap-y-3 max-sm:gap-y-1.5 items-start kt-text-body">
              <span class="pt-1.5 text-warm-500">{{ t("add.listeners") }}</span>
              <ChipToggles v-model="form.listeners" :label="t('add.listeners')" :options="creatures" :empty="t('add.noCreatures')" />
              <span class="pt-1.5 text-warm-500">{{ t("add.senders") }}</span>
              <ChipToggles v-model="form.senders" :label="t('add.senders')" :options="creatures" :empty="t('add.noCreatures')" />
            </div>
            <span v-if="shown.members" class="kt-text-caption text-coral">{{ t(errors.members) }}</span>
          </template>
        </fieldset>

        <footer class="kt-v2-line shrink-0 border-t px-5 py-3 flex flex-col gap-2">
          <div v-if="(resume ? resume.steps : plan).length" class="flex flex-wrap items-center gap-1.5 kt-text-caption text-warm-500" data-test="add-plan">
            <span class="font-semibold uppercase tracking-wide">{{ resume ? t("add.remaining") : t("add.plan") }}</span>
            <span v-for="(s, i) in toldSteps(resume ? resume.steps : plan)" :key="i" data-test="add-step" class="kt-v2-edge px-2 py-0.5 rounded-md border font-mono text-warm-700 dark:text-warm-200">{{ stepLabel(s) }}</span>
          </div>
          <div v-if="failure" class="kt-text-caption text-coral" role="alert" data-test="add-failure">{{ failure }}</div>
          <div class="flex items-center justify-end gap-2">
            <button type="button" class="h-8 px-4 rounded-lg kt-text-body text-warm-600 dark:text-warm-300 hover:bg-warm-200/60 dark:hover:bg-warm-800 disabled:opacity-50" :disabled="busy" @click="close">{{ resume || form.kind === "guest" ? t("add.done") : t("add.cancel") }}</button>
            <button v-if="form.kind !== 'guest'" type="button" class="h-8 px-4 rounded-lg kt-text-body bg-iolite text-white hover:bg-iolite-shadow disabled:opacity-50" :disabled="busy" data-test="add-submit" data-control="session.create" @click="submit">{{ busy ? t("add.working") : resume ? t("add.retry") : t("add.submit") }}</button>
          </div>
        </footer>
      </div>
    </section>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from "vue"

import { wheelAlong } from "@/design/dom/wheelAlong"
import FoldSummary from "@/design/FoldSummary.vue"
import { useLayer } from "@/design/dom/useLayer"
import PackageTools from "@/features/worksAt/PackageTools.vue"
import WorksAtField from "@/features/worksAt/WorksAtField.vue"
import { usePackageTools } from "@/features/worksAt/usePackageTools"
import { placeNode } from "@/platform/api/placeNode"
import { placeText, usePlacesStore } from "@/state/places/places"
import { machineName } from "@/state/machines/machineName"
import ConnectPanel from "@/features/connect/ConnectPanel.vue"
import ChipToggles from "@/features/session/add/ChipToggles.vue"
import ConfigPicker from "@/features/newSession/ConfigPicker.vue"
import LocalPathField from "@/features/newSession/LocalPathField.vue"
import WiringPart from "@/features/session/add/WiringPart.vue"
import { ADD_KINDS, NEW, buildAddPlan, emptyAddForm, joinedChannels, suggestName, toldSteps, validateAddForm } from "@/state/sessions/adding/addPlan"
import { lastWorkdir, rememberWorkdir } from "@/state/newSession/lastWorkdir"
import { configAPI } from "@/platform/api/api"
import { errorText, runAddPlan } from "@/state/sessions/adding/runAddPlan"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { visibleChannels } from "@/state/sessions/members/sessionChannels"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { unansweredFrom } from "@/platform/api/refusals"
import { useI18n } from "@/platform/i18n/i18n"
import { useBackClose } from "@/platform/navigation/useBackClose"

/**
 * "Add to session": one dialog for every way to grow a running session —
 * a creature from a catalog config, a local path or an inline/imported
 * document (with its channel and output wiring), a terrarium recipe merged
 * in, a channel with members, or Claude Code, Codex, agy and others. Shows the steps it will run, applies them
 * in order, and on a failed step offers to retry the remaining ones. A creature
 * may run on another machine than the session; it joins by its first channel. Its tools
 * may work at a place of their own.
 */
const props = defineProps({
  kind: { type: String, default: "creature" },
  // The channel it was opened from: a new creature joins it, and the page stays there.
  channel: { type: String, default: "" },
})

const INPUT = "kt-v2-edge kt-v2-panel px-3 rounded-lg border text-warm-800 dark:text-warm-100 placeholder:text-warm-500 focus:outline-none focus:border-iolite"
const BUTTON = "kt-v2-edge kt-v2-panel h-8 px-3 rounded-lg border kt-text-body text-warm-700 dark:text-warm-200 hover:border-iolite/50 flex items-center gap-1.5 disabled:cursor-not-allowed"
const TALKS = ["creature", "inline"]
const YAML_SAMPLE = 'system_prompt: "You review diffs and report risks."\ncontroller:\n  llm: codex/gpt-6.2-sol\ntools:\n  - read\n  - grep'

const ctx = useSessionV2()
const t = useV2T()
const { t: it } = useI18n()

const creatures = computed(() => (ctx.instance.value?.creatures || []).map((c) => c.name))
// Everybody in the session talks in a new channel, and a creature in the channel it is added from.
// Added from anywhere else it talks with the others at once.
const joining = (kind) => ({
  ...(props.channel ? { listen: [props.channel], send: [props.channel] } : TALKS.includes(kind) ? joinedChannels(emptyAddForm(kind), existingChannels.value) : {}),
  listeners: [...creatures.value],
  senders: [...creatures.value],
})
const fileInput = ref(null)
const importedFrom = ref("")
const importError = ref("")
const attempted = ref(false)
const busy = ref(false)
const failure = ref("")
const resume = ref(null)

const home = computed(() => ctx.instance.value?.home_node || "_host")
const existingChannels = computed(() => visibleChannels(ctx.instance.value).map((c) => c.name))
const form = reactive({ ...emptyAddForm(props.kind), ...joining(props.kind) })
const errors = computed(() => validateAddForm(form, { creatures: creatures.value, channels: existingChannels.value }))
const valid = computed(() => Object.keys(errors.value).length === 0)
const places = usePlacesStore()
/** The place where everybody in the session works, whom a new creature joins unless told otherwise. */
const shared = computed(() => {
  const [first, ...others] = (ctx.instance.value?.creatures || []).map((c) => c.works_at?.text || "")
  return first && others.every((text) => text === first) ? ctx.instance.value.creatures[0].works_at : null
})
const withOthers = () => (shared.value ? { place: shared.value.base, pwd: shared.value.folder || "" } : {})
Object.assign(form, withOthers())
const base = computed(() => places.choiceOf(form.place)?.base || form.place)
const filesNode = computed(() => (base.value ? placeNode(form.machine || home.value, base.value) : form.machine))
const { names: packageNames, allowed: packageTools } = usePackageTools({ config: () => form.configPath, place: () => form.place, node: () => form.machine || home.value })
/** What the start says of another place for the tools. */
const placed = computed(() => (form.place ? { works_at: placeText(places.choiceOf(form.place)?.id || form.place, form.pwd.trim()), package_tools_here: packageTools.value } : shared.value ? { works_at: "" } : {}))
const plan = computed(() => (valid.value ? buildAddPlan(form, creatures.value, placed.value) : []))
const shown = computed(() => {
  const out = {}
  for (const [k, v] of Object.entries(errors.value)) {
    if (attempted.value || (k === "name" && form.name) || ["newChannels", "outputTo", "inputsFrom", "members"].includes(k)) out[k] = v
  }
  return out
})
const wiringErrors = computed(() => Object.fromEntries(["newChannels", "outputTo", "inputsFrom"].flatMap((k) => (shown.value[k] ? [[k, t(shown.value[k])]] : []))))

async function talkTo(guest) {
  await ctx.refresh()
  ctx.showConversation(guest.name)
  close()
}

/** The program that KT started is in the session: show its conversation. */
async function joined({ name }) {
  await ctx.refresh()
  ctx.chat.openTab?.(name)
  if (ctx.phone.value) ctx.setTab("chat")
  close()
}

function setKind(kind) {
  Object.assign(form, emptyAddForm(kind), joining(kind), withOthers())
  importedFrom.value = ""
  importError.value = ""
  attempted.value = false
  failure.value = ""
}

/** Let its tools work at a place, or add the whole creature on a machine. */
async function workAt({ node, place, folder }) {
  form.place = place
  await setMachine(node)
  if (place) form.pwd = folder || lastWorkdir(filesNode.value)
  else if (!form.machine) form.pwd = ""
}

/** Add it on this machine; "" when the chosen one has left. */
async function setMachine(node) {
  const machine = node === home.value ? "" : node
  if (!node || machine === form.machine) return
  Object.assign(form, { machine, configPath: "", pwd: machine && lastWorkdir(machine) })
  if (!machine) return
  Object.assign(form, joinedChannels(form, existingChannels.value))
  if (form.pwd) return
  try {
    const info = await configAPI.getServerInfo({ onNode: machine })
    if (form.machine === machine && !form.pwd && !form.place) form.pwd = info?.workdir || info?.cwd || ""
  } catch {
    /* the field stays editable */
  }
}

function suggestFrom(source) {
  if (!form.name.trim() && source) form.name = suggestName(source, creatures.value)
}

async function importFile(event) {
  const file = event.target.files?.[0]
  event.target.value = ""
  if (!file) return
  importError.value = ""
  try {
    form.configYaml = await file.text()
    importedFrom.value = file.name
    suggestFrom(file.name)
  } catch (err) {
    importError.value = errorText(err)
  }
}

function stepLabel(s) {
  const name = (ref) => (ref === NEW ? form.name.trim() : ref)
  switch (s.op) {
    case "addChannel":
      return t("add.step.addChannel", { name: s.name })
    case "startThere":
      return t("add.step.startThere", { name: s.body.name, machine: machineName(s.body.on_node, it) })
    case "addCreature":
      return t("add.step.addCreature", { name: s.body.name })
    case "addOutput":
      return t("add.step.addOutput", { from: name(s.from), to: name(s.to) })
    case "wire":
      return t(`add.step.${s.direction}`, { channel: s.channel, creatures: s.creatures.map(name).join(", ") })
    case "applyRecipe":
      return t("add.step.applyRecipe", {
        path: s.configPath
          .replace(/[\\/]+$/, "")
          .split(/[\\/]/)
          .pop(),
      })
    default:
      return s.op
  }
}

function conversationToOpen() {
  if (form.kind === "creature" || form.kind === "inline") return form.name.trim()
  if (form.kind === "channel") return `ch:${form.name.trim()}`
  return ""
}

async function submit() {
  attempted.value = true
  failure.value = ""
  if (busy.value) return
  if (!resume.value && !valid.value) return
  const steps = resume.value ? resume.value.steps : plan.value
  const total = resume.value ? resume.value.total : steps.length
  const before = resume.value ? total - steps.length : 0
  busy.value = true
  try {
    await runAddPlan(ctx.sessionId.value, steps, undefined, { createdId: resume.value?.createdId, startedIn: resume.value?.startedIn })
  } catch (err) {
    const index = err?.index ?? 0
    const done = before + index
    // Nothing applied yet: the form stays editable so the input can be fixed.
    resume.value = done > 0 ? { steps: steps.slice(index), createdId: err?.createdId ?? null, startedIn: err?.startedIn ?? null, total } : null
    const cause = err?.error ?? err
    const said = unansweredFrom(cause) || !done ? errorText(cause) : t("add.failed", { n: done + 1, error: errorText(cause) })
    failure.value = done > 0 ? `${said} ${t("add.applied", { done, total })}` : said
    busy.value = false
    if (done > 0) await ctx.refresh()
    return
  }
  busy.value = false
  if (filesNode.value) rememberWorkdir(filesNode.value, form.pwd.trim())
  await ctx.refresh()
  const open = conversationToOpen()
  if (open && !(props.channel && form.listen.includes(props.channel))) {
    ctx.chat.openTab?.(open)
    if (ctx.phone.value) ctx.setTab("chat")
  }
  ctx.closeAdd()
}

function close() {
  if (!busy.value) ctx.closeAdd()
}
useBackClose(close)

const panelEl = ref(null)
useLayer(panelEl, { close })

const kindsEl = ref(null)
onMounted(() => {
  kindsEl.value.querySelector(`[data-test="add-kind-${form.kind}"]`)?.scrollIntoView?.({ inline: "center", block: "nearest" })
})
</script>
