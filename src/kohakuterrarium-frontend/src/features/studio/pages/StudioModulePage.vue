<template>
  <div class="h-full w-full">
    <EditorFrame frame-id="module-editor" :tabs="tabs" :active-tab="activeTab" @tab:select="onTabSelect" @tab:close="onTabClose">
      <template #head>
        <ModuleHead :kind="kindParam" :name="nameParam" :path="mod.path" :dirty="mod.dirty || docDirty" :saving="mod.saving || docSaving" :checking="checking" :check="checkResult" @back="goBack" @save="onSave" @discard="onDiscard" @check="onCheck" />
      </template>

      <template #main>
        <div v-if="!ws.isOpen" class="h-full flex items-center justify-center text-warm-500 kt-text-body">
          {{ t("studio.common.loading") }}
        </div>
        <SourceGuard v-else-if="blockedSource" :kind="kindParam" :name="nameParam" :source="blockedSource" @back="goBack" />
        <div v-else-if="mod.loading && !mod.saved" class="h-full flex items-center justify-center text-warm-500 kt-text-body">
          {{ t("studio.common.loading") }}
        </div>
        <NotFound v-else-if="loadError404" :kind="kindParam" :name="nameParam" @back="goBack" />
        <div v-else-if="mod.error" class="h-full flex flex-col items-center justify-center gap-2 text-warm-500 px-6">
          <div class="i-carbon-warning text-2xl text-coral" />
          <div class="kt-text-body text-coral">{{ mod.error.message || t("studio.common.error") }}</div>
          <KButton variant="ghost" size="sm" @click="reload">{{ t("common.retry") }}</KButton>
        </div>
        <template v-else>
          <SkillDocEditor v-if="activeTab === 'doc'" :kind="kindParam" :name="nameParam" @dirty-change="onDocDirtyChange" @saving-change="onDocSavingChange" @saved="onDocSaved" @close="onTabClose('doc')" />
          <div v-else class="h-full flex flex-col">
            <PackageNote v-if="mod.saved" :pkg="ws.summary?.package" :copy-loads="mod.saved.copy_loads" class="kt-v2-line shrink-0 px-3 py-2 border-b">
              <KButton size="sm" variant="secondary" icon="i-carbon-copy" :disabled="copying || mod.saving" data-test="module-copy" @click="onCopy">{{ t(copyTexts(ws.summary?.package).button) }}</KButton>
            </PackageNote>
            <RunningNote v-if="saves && !mod.refusal" :creatures="users" :saves="saves" />
            <ModuleMain class="flex-1 min-h-0" :kind="kindParam" :name="nameParam" :mode="mod.mode" :form="mod.form" :execute-body="mod.executeBody" :raw-source="mod.rawSource" :warnings="mod.warnings" :refusal="mod.refusal" :switching="mod.switching" :doc-refresh-key="docRefreshKey" @mode-change="onModeChange" @raw-change="onRawChange" @patch-form="onPatchForm" @execute-body-change="onExecuteBodyChange" @save="onSave" @open-doc="openDocTab" />
          </div>
        </template>
      </template>

      <template #right>
        <ModuleSide v-if="mod.saved" :kind="kindParam" :name="nameParam" :path="mod.path" :current-identity="currentIdentity" :refresh-key="introspectKey" @open-creature="openCreature">
          <template v-if="kindParam === 'tools'" #default><ToolTrial :name="nameParam" :params="mod.form.params || []" :by-hand="mod.form.params_editable === false" :source="mod.saved.raw_source" :root="ws.root" :dirty="mod.dirty" :save="saveModule" /></template>
        </ModuleSide>
        <div v-else class="h-full flex items-center justify-center kt-text-caption text-warm-500">
          {{ t("studio.common.loading") }}
        </div>
      </template>
    </EditorFrame>
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from "vue"
import { ElMessage } from "element-plus"

import KButton from "@/features/studio/common/KButton.vue"
import PackageNote from "@/features/catalog/PackageNote.vue"
import { copyTexts } from "@/features/catalog/packageCopy"
import RunningNote from "@/features/studio/common/RunningNote.vue"
import EditorFrame from "@/features/studio/frame/EditorFrame.vue"
import ModuleHead from "@/features/studio/module/ModuleHead.vue"
import ModuleMain from "@/features/studio/module/forms/ModuleMain.vue"
import ModuleSide from "@/features/studio/module/preview/ModuleSide.vue"
import NotFound from "@/features/studio/module/NotFound.vue"
import SkillDocEditor from "@/features/studio/module/SkillDocEditor.vue"
import SourceGuard from "@/features/studio/module/SourceGuard.vue"
import ToolTrial from "@/features/studio/module/preview/ToolTrial.vue"
import { useStudioModuleStore } from "@/features/studio/store/module"
import { useStudioWorkspaceStore } from "@/features/studio/store/workspace"
import { moduleAPI } from "@/features/studio/store/api"
import { PROJECT_REF, rememberWorkspace } from "@/features/studio/app/useStudioRoute"
import { useStudioNav } from "@/features/studio/store/useStudioNav"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/studioTexts"
import { registerUnsaved } from "@/platform/pageVersion/unsavedWork"

const KNOWN_KINDS = new Set(["tools", "subagents", "triggers", "plugins", "inputs", "outputs"])

const props = defineProps({
  moduleKindProp: { type: String, required: true },
  moduleNameProp: { type: String, required: true },
})

const { t } = useI18n()
const studioNav = useStudioNav()

const ws = useStudioWorkspaceStore()
const mod = useStudioModuleStore()

const kindParam = computed(() => props.moduleKindProp)
const nameParam = computed(() => props.moduleNameProp)

// Tab state — the middle column swaps between the editor tab and the
// skill-doc tab. Mirrors the plan's "system prompt → Edit ⟶" flow.
const activeTab = ref("editor")
const docTabOpen = ref(false)
const docDirty = ref(false)
registerUnsaved("studio", () => Boolean(mod.dirty || docDirty.value))
const docSaving = ref(false)
const docRefreshKey = ref(0)

// Changes after every save, so that the side column reads options and users again.
const introspectKey = ref(0)
const saves = ref(0)
const users = computed(() => (ws.modulesByKind[kindParam.value] || []).find((m) => m.name === nameParam.value)?.users || [])

// The field that names a module, by kind.
const currentIdentity = computed(() => {
  const form = mod.form || {}
  switch (kindParam.value) {
    case "tools":
      return form.tool_name || ""
    case "subagents":
    case "plugins":
      return form.name || ""
    case "triggers":
      return form.setup_tool_name || ""
    default:
      return ""
  }
})

const tabs = computed(() => {
  const entries = [
    {
      id: "editor",
      label: `${kindParam.value} / ${nameParam.value || ""}`,
      icon: "i-carbon-code",
      pinned: true,
      dirty: mod.dirty,
    },
  ]
  if (docTabOpen.value) {
    entries.push({
      id: "doc",
      label: t("studio.module.doc.tabLabel"),
      icon: "i-carbon-document-blank",
      dirty: docDirty.value,
    })
  }
  return entries
})

const blockedSource = computed(() => {
  if (!ws.isOpen || !ws.summary) return null
  const list = ws.modulesByKind[kindParam.value] || []
  const entry = list.find((m) => m.name === nameParam.value)
  if (!entry) return null // unknown yet — let load() surface the 404
  if (entry.editable === true) return null
  if (!entry.source || entry.source === "workspace") return null
  return entry.source
})

const loadError404 = computed(() => {
  return mod.error?.status === 404
})

onMounted(async () => {
  await ws.hydrate()
  if (!ws.isOpen || !KNOWN_KINDS.has(kindParam.value)) return
  await reload()
  window.addEventListener("keydown", onKeyDown, { capture: true })
  window.addEventListener("beforeunload", onBeforeUnload)
})

onUnmounted(() => {
  window.removeEventListener("keydown", onKeyDown, { capture: true })
  window.removeEventListener("beforeunload", onBeforeUnload)
  mod.close()
})

watch([kindParam, nameParam], async ([k, n], [pk, pn]) => {
  if (k !== pk || n !== pn) {
    closeDocTab(true)
    await reload()
  }
})

async function reload() {
  if (blockedSource.value) {
    mod.close()
    return
  }
  if (!kindParam.value || !nameParam.value) return
  await mod.load(kindParam.value, nameParam.value)
}

function goBack() {
  if (ws.root) {
    studioNav.openWorkspace(ws.root)
  } else {
    studioNav.openHome()
  }
}

// ── Tabs ────────────────────────────────────────────────────────

function onTabSelect(id) {
  activeTab.value = id
}

function onTabClose(id) {
  if (id !== "doc") return
  if (docDirty.value) {
    const ok = window.confirm(t("studio.module.doc.confirmClose"))
    if (!ok) return
  }
  closeDocTab(true)
}

function openDocTab() {
  docTabOpen.value = true
  activeTab.value = "doc"
}

function closeDocTab(force = false) {
  if (!force && docDirty.value) return
  docTabOpen.value = false
  docDirty.value = false
  docSaving.value = false
  if (activeTab.value === "doc") activeTab.value = "editor"
}

function onDocDirtyChange(next) {
  docDirty.value = !!next
}

function onDocSavingChange(next) {
  docSaving.value = !!next
}

function onDocSaved() {
  docRefreshKey.value += 1
}

// ── Module editing ──────────────────────────────────────────────

function onModeChange(next) {
  mod.setMode(next)
}

function onRawChange(next) {
  mod.setRawSource(next)
}

function onPatchForm(path, value) {
  mod.patchForm(path, value)
}

function onExecuteBodyChange(next) {
  mod.setExecuteBody(next)
}

async function onSave() {
  // Ctrl-S dispatches to whichever tab is active. The SkillDocEditor
  // handles its own persistence when it's the active surface.
  if (activeTab.value === "doc") return
  if (!mod.dirty || mod.saving) return
  await saveModule()
}

/** Write the module; whether that worked. */
async function saveModule() {
  const res = await mod.save()
  if (!res?.ok) return false
  saves.value += 1
  introspectKey.value += 1
  ws.refresh().catch(() => {})
  return true
}

const copying = ref(false)

/** Open a copy in the user's own project; what is not saved yet goes with it. */
async function onCopy() {
  if (docDirty.value && !window.confirm(t("studio.module.doc.confirmClose"))) return
  copying.value = true
  try {
    const made = await moduleAPI.copy(mod.kind, mod.name)
    if (mod.dirty) mod.leaveDraft(made)
    mod.discard()
    closeDocTab(true)
    const { done } = copyTexts(ws.summary?.package)
    await ws.open(PROJECT_REF)
    rememberWorkspace(PROJECT_REF)
    ElMessage.success(t(done, { name: made.name }))
    studioNav.openModule(made.kind, made.name, { workspace: made.root })
    // Under another name the page loads it by itself.
    if (made.name === nameParam.value) {
      await reload()
      introspectKey.value += 1
      docRefreshKey.value += 1
    }
  } catch (err) {
    ElMessage.error(err?.message || String(err))
  } finally {
    copying.value = false
  }
}

const checking = ref(false)
const checkResult = ref(null)

/** Check loads what is on disk, so unsaved edits are saved first. */
async function onCheck() {
  if (checking.value) return
  checking.value = true
  try {
    if (mod.dirty && !(await saveModule())) return
    checkResult.value = await moduleAPI.check(kindParam.value, nameParam.value)
  } catch (err) {
    checkResult.value = { ok: false, errors: [{ message: err?.message || String(err) }] }
  } finally {
    checking.value = false
  }
}

watch([kindParam, nameParam], () => {
  checkResult.value = null
  saves.value = 0
})

function openCreature(name) {
  studioNav.openCreature(name, { workspace: ws.root })
}

function onDiscard() {
  if (activeTab.value === "doc") return
  mod.discard()
}

function onKeyDown(e) {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
    e.preventDefault()
    onSave()
  }
  if (e.key === "Escape" && document.activeElement instanceof HTMLElement) {
    document.activeElement.blur()
  }
}

function onBeforeUnload(e) {
  if (mod.dirty || docDirty.value) {
    e.preventDefault()
    e.returnValue = ""
  }
}
</script>
