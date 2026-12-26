<template>
  <div v-if="absent" class="kt-ext-notice" data-test="ext-owner-absent" :data-ext="key"><span class="i-carbon-plug" />{{ scope.away ? t("machine.away", { machine: scope.away }) : t("extensions.panelAbsent") }}</div>
  <div v-else-if="elsewhere" class="kt-ext-notice" data-test="ext-elsewhere">
    <span class="i-carbon-application-web" />
    <div class="min-w-0 flex flex-col items-start gap-2">
      <span>{{ t(ofApp ? "extensions.inApp" : "extensions.inBrowser", { name: contribution.label }) }}</span>
      <NoticeButton v-if="!ofApp" @click="openExternal(pageOrigin())">{{ t("extensions.openBrowser") }}</NoticeButton>
    </div>
  </div>
  <div v-else class="kt-ext-contribution kt-v2" :class="inline ? 'min-w-0' : 'h-full w-full overflow-auto'" :data-ext="key">
    <p v-if="madeForOther" class="m-0 mb-3 flex items-start gap-2 kt-text-caption text-warm-500" :class="{ 'px-3 pt-3': contribution.kind !== 'settings' }" data-test="ext-made-for-other">
      <span class="i-carbon-information mt-0.5 shrink-0" />
      <span>
        {{ t("extensions.madeForOther", { pkg, version: findPackage(pkg).version }) }}
        <button type="button" class="text-iolite hover:underline" @click="openLibrary">{{ t("setup.library") }}</button>
      </span>
    </p>
    <FrameHost v-if="contribution.isolation === 'frame'" :pkg="pkg" :contribution="contribution" :owner="owner" :inline="inline" />
    <div v-else-if="failure" class="kt-ext-notice !text-coral" data-test="ext-error">
      <span class="i-carbon-warning-alt" />
      <div class="min-w-0">
        <div class="font-medium">{{ t("extensions.partFailed", { name: contribution.label, pkg }) }}</div>
        <pre class="kt-text-caption whitespace-pre-wrap break-words">{{ failure }}</pre>
        <NoticeButton @click="retry">{{ t("common.retry") }}</NoticeButton>
      </div>
    </div>
    <div v-else-if="!component || waitingForOwner" class="kt-ext-notice" data-test="ext-loading">
      <span class="i-carbon-renew kohaku-pulse" />
      <span>{{ t("extensions.partLoading", { name: contribution.label }) }}</span>
    </div>
    <Suspense v-else>
      <component :is="component" v-bind="$attrs" />
    </Suspense>
  </div>
</template>

<script setup>
import { computed, onErrorCaptured, onUnmounted, provide, ref, watch } from "vue"

import { createOwnerClient } from "@/ext/host/frame/ownerClient"
import { useOwnerScope } from "@/ext/host/frame/ownerScope"
import { EXTENSION_INJECT_KEY, OWNER_INJECT_KEY } from "@/ext/kinds/keys"
import { contributionComponents, contributionKey, findPackage, runtime } from "@/ext/kinds/state"
import { useTabsStore } from "@/state/tabs/tabs"
import { editorApp, inEditor } from "@/platform/desktop/vscode/editor"
import { pageOrigin } from "@/platform/hosts/pageOrigin"
import { useI18n } from "@/platform/i18n/i18n"
import { openExternal } from "@/platform/links/openLinks"
import { lazyView } from "@/platform/pageVersion/lazyView"

defineOptions({ inheritAttrs: false })

const NoticeButton = lazyView(() => import("@/ext/host/frame/NoticeButton.vue"), { prefetch: false, early: true, quiet: true })
const FrameHost = lazyView(() => import("@/ext/host/frame/FrameHost.vue"), { prefetch: false })

const props = defineProps({
  pkg: { type: String, required: true },
  contribution: { type: Object, required: true },
})

const { t } = useI18n()
const key = computed(() => contributionKey(props.pkg, props.contribution.id))
// The page of a package runs only where the page of KT comes from KT itself.
const elsewhere = computed(() => inEditor() && !findPackage(props.pkg)?.builtin)
// The desktop app shows its KT to no browser.
const ofApp = editorApp() !== ""
const component = computed(() => contributionComponents.get(key.value) || null)
const renderError = ref("")
const loadError = ref("")
const failure = computed(() => renderError.value || loadError.value)
const INLINE_KINDS = ["tool-renderer", "trigger-renderer", "message-renderer", "message-decorator", "graph-badge", "graph-panel"]
const inline = computed(() => INLINE_KINDS.includes(props.contribution.kind))

const madeForOther = computed(() => !inline.value && findPackage(props.pkg)?.fits === false)
const openLibrary = () => useTabsStore().openTab({ kind: "catalog", id: "catalog", view: "installed" })

const scope = useOwnerScope()
const owner = createOwnerClient(props.contribution.owner || `package:${props.pkg}`, scope)
provide(OWNER_INJECT_KEY, owner)

// A plugin's side panel shows its content only while the focused creature has that plugin loaded.
const ownerGated = props.contribution.kind === "panel"
if (ownerGated) owner.start()
const absent = computed(() => ownerGated && owner.status.value === "absent")
const waitingForOwner = computed(() => ownerGated && owner.status.value !== "ready" && owner.status.value !== "error")

// Forwards to the package's ``kt`` handle, which exists once its entry has loaded.
const handleFacade = new Proxy(
  {},
  {
    get(_target, prop) {
      const handle = findPackage(props.pkg)?.handle
      if (!handle) throw new Error(`${props.pkg}: extension handle used before its entry loaded`)
      return handle[prop]
    },
  },
)
provide(EXTENSION_INJECT_KEY, handleFacade)

async function load() {
  loadError.value = ""
  if (elsewhere.value || props.contribution.isolation === "frame") return
  try {
    await runtime.ensureLoaded(props.pkg)
    if (!contributionComponents.get(key.value)) {
      loadError.value = t("extensions.notRegistered", { id: props.contribution.id })
    }
  } catch (err) {
    loadError.value = err?.message || String(err)
  }
}

function retry() {
  renderError.value = ""
  load()
  if (ownerGated) owner.refresh()
}

onErrorCaptured((err) => {
  renderError.value = err?.stack || err?.message || String(err)
  return false
})

onUnmounted(() => owner.dispose())

watch(key, load, { immediate: true })
</script>

<style scoped>
.kt-ext-notice {
  display: flex;
  gap: 0.5rem;
  align-items: flex-start;
  padding: 1rem;
  font-size: var(--kt-fs-caption);
  color: var(--color-text-muted);
}
</style>
