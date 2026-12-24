<template>
  <TouchPage :title="t(pick ? 'touch.files.pick' : 'touch.files.title')" :sub="folders.length === 1 ? pathEnd(folders[0].pwd) : ''" :scroll="false" test-id="files-page" @back="$emit('back')">
    <template #actions>
      <TextSizeButton place="files" :class="ACTION" class="text-lg" />
      <button v-if="!pick && view === 'changes'" type="button" :class="ACTION" :aria-label="t('touch.files.reload')" data-test="files-reload" @click="reload"><span class="i-carbon-renew text-lg" :class="loading ? 'animate-spin' : ''" /></button>
    </template>
    <div v-if="!pick" role="tablist" class="shrink-0 grid grid-cols-2 gap-1 mx-3.5 mt-3 p-1 rounded-xl bg-warm-200/60 dark:bg-warm-800/70">
      <button v-for="id in ['changes', 'all']" :key="id" type="button" role="tab" :aria-selected="view === id" class="min-w-0 h-11 px-2 rounded-lg text-[15px] truncate" :class="view === id ? 'kt-v2-panel shadow-sm font-semibold text-warm-800 dark:text-warm-100' : 'text-warm-600 dark:text-warm-400'" :data-test="`files-view-${id}`" @click="view = id">
        {{ id === "changes" && total != null ? `${t("touch.files.changes")} ${total}` : t(`touch.files.${id}`) }}
      </button>
    </div>
    <FolderBrowser v-if="pick || view === 'all'" class="flex-1 min-h-0" :folders="folders" :editable="!pick" @open="openFile" @changed="reload" />
    <div v-else v-text-place="'files'" :style="textZoom('files')" class="flex-1 min-h-0 overflow-y-auto overscroll-contain pb-6" data-test="files-changes">
      <div v-if="names.length > 1" class="flex gap-2 px-3.5 pt-3 overflow-x-auto scrollbar-none" @wheel="wheelAlong">
        <button v-for="name in ['', ...names]" :key="name" type="button" :aria-pressed="who === name" class="kt-v2-b h-11 px-3.5 shrink-0 max-w-48 truncate border rounded-full text-sm" :class="who === name ? 'bg-iolite/12 border-iolite/50 font-semibold text-iolite dark:text-iolite-light' : 'kt-v2-line text-warm-700 dark:text-warm-300'" :data-test="`files-who-${name || 'all'}`" @click="who = name">{{ name || t("touch.files.everyone") }}</button>
      </div>
      <section v-for="part in parts" :key="part.key">
        <h2 v-if="parts.length > 1" class="m-0 px-4 pt-4 font-mono text-[13px] font-semibold text-warm-800 dark:text-warm-100 break-words">{{ pathEnd(part.pwd) }}</h2>
        <p v-if="part.error" :class="NOTE" class="!text-coral-shadow dark:!text-coral-light" role="alert">{{ part.error }}</p>
        <p v-if="part.reason" :class="NOTE" data-test="files-reason">{{ t(part.reason) }}</p>
        <template v-for="group in part.groups" :key="group.id">
          <h3 :class="CAP">{{ t(`touch.files.${group.id}`) }} {{ group.rows.length }}</h3>
          <FileRow v-for="row in group.rows" :key="row.key" :row="row" :show-who="creatures > 1" @click="openRow(row)" />
        </template>
        <p v-if="!part.groups.length && !part.loading && !part.error" :class="NOTE" data-test="files-none">{{ t(who ? "touch.files.noneBy" : "touch.files.none", { name: who }) }}</p>
        <p v-if="part.loading && !part.groups.length" :class="NOTE">{{ t("touch.session.loading") }}</p>
        <p v-if="part.truncated" :class="NOTE">{{ t("touch.files.listCut") }}</p>
        <template v-if="part.repos.length">
          <h3 :class="CAP">{{ t("touch.files.repos") }}</h3>
          <button v-for="other in part.repos" :key="other.root" type="button" :class="ROW" @click="showRepo(part, other)">
            <span class="i-carbon-branch text-lg text-warm-500 shrink-0" />
            <span class="flex-1 min-w-0"
              ><span class="block truncate text-[15px] leading-[21px] text-warm-800 dark:text-warm-100" dir="rtl"
                ><bdi>{{ other.name }}</bdi></span
              ><span v-if="other.branch" class="block truncate text-[13px] leading-[18px] text-warm-600 dark:text-warm-400">{{ other.branch }}</span></span
            >
            <span class="i-carbon-chevron-right text-warm-400 shrink-0" />
          </button>
        </template>
        <p v-if="part.base" :class="NOTE" data-test="files-base">{{ part.base.branch ? t("touch.files.against", { branch: part.base.branch }) : t("touch.files.againstLast") }}</p>
      </section>
      <p v-if="unread" :class="NOTE" class="!pt-0" data-test="files-unread">{{ t("touch.files.unread") }}</p>
    </div>
  </TouchPage>
</template>

<script setup>
import { computed, onMounted, ref, watch } from "vue"

import { wheelAlong } from "@/design/dom/wheelAlong"
import TextSizeButton from "@/design/textSize/TextSizeButton.vue"
import { tabKeyFor } from "@/features/session/model/creatureKeys"
import { useAskAbout } from "@/features/session/model/files/reference/useAskAbout"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import FileRow from "@/features/session/touch/files/FileRow.vue"
import FolderBrowser from "@/features/session/touch/files/FolderBrowser.vue"
import { folderRows, fullPath, pathBelow, pathKey, workFolders, writtenFiles } from "@/features/session/touch/files/changes"
import { ACTION, CAP, NOTE, ROW } from "@/features/session/touch/files/look"
import { useChanges } from "@/features/session/touch/files/useChanges"
import { pathEnd } from "@/features/shell/waiting/approval"
import TouchPage from "@/features/shell/touch/TouchPage.vue"
import { useI18n } from "@/platform/i18n/i18n"
import { textZoom } from "@/platform/textSize/sizes"
import { vTextPlace } from "@/platform/textSize/textPlace"

/**
 * The files of a session: what changed since the last commit, first what its
 * creatures wrote, and all files of the folders they work in. With
 * `payload.pick` a file is chosen for the shown chat's message to point at; `payload.repo` (`{creature, root}`) shows one other repository.
 */
const props = defineProps({ payload: { type: Object, default: () => ({}) } })
defineEmits(["back"])

const REASONS = { not_a_repository: "noRepo", no_working_dir: "noFolder", timeout: "tooSlow" }

const ctx = useSessionV2()
const chat = ctx.chat
const { t } = useI18n()
const changes = useChanges(ctx)
const about = useAskAbout(ctx)

const view = ref("changes")
const who = ref("")
const pick = computed(() => !!props.payload.pick)
const repo = computed(() => props.payload.repo || null)
const creatures = computed(() => ctx.instance.value?.creatures?.length || 0)
const allFolders = computed(() => workFolders(ctx.instance.value))
const folders = computed(() => (repo.value ? allFolders.value.filter((f) => f.creature === repo.value.creature).map((f) => ({ ...f, pwd: repo.value.root })) : allFolders.value))
const written = computed(() => writtenFiles(chat, ctx.instance.value))
const names = computed(() => [...new Set([...written.value.values()].flatMap((file) => file.who))])
// What a creature wrote is known only of conversations that were opened.
const unread = computed(() => (ctx.instance.value?.creatures || []).some((c) => !chat.messagesByTab?.[tabKeyFor(c.name, chat._rootSourceName)]))

const parts = computed(() =>
  folders.value.map((folder) => {
    const { data, loading, error } = changes.at(folder.creature, repo.value?.root)
    const { here, other } = folderRows(folder, data, repo.value ? withinRepo(folder) : written.value)
    const mine = who.value ? here.filter((row) => row.who.includes(who.value)) : here
    const groups = [
      { id: "here", rows: mine },
      { id: "other", rows: who.value ? [] : other },
    ].filter((group) => group.rows.length)
    const reason = data && !data.base && data.reason ? `touch.files.${REASONS[data.reason] || "unreadable"}` : ""
    return { key: `${folder.node}:${folder.pwd}`, pwd: folder.pwd, groups, loading, error, reason, base: data?.base, truncated: !!data?.truncated, creature: folder.creature, repos: who.value ? [] : otherRepos(data) }
  }),
)
const loading = computed(() => parts.value.some((part) => part.loading))
const total = computed(() => (parts.value.some((part) => part.loading && !part.groups.length) ? null : parts.value.reduce((sum, part) => sum + part.groups.reduce((n, group) => n + group.rows.length, 0), 0)))

const isBelow = (base, path) => pathBelow(base, path) !== path
const withinRepo = (folder) => new Map([...written.value].filter(([, file]) => isBelow(folder.pwd, file.path)))

function otherRepos(data) {
  const shown = pathKey(fullPath("", data?.root || ""))
  return (data?.repos || [])
    .map((r) => ({ ...r, path: fullPath("", r.root) }))
    .filter((r) => pathKey(r.path) !== shown)
    .map((r) => ({ ...r, name: pathBelow(data.root, r.path) }))
}

const load = () => Promise.all(folders.value.map((folder) => changes.load(folder.creature, repo.value?.root)))
const reload = () => void load()

onMounted(() => !pick.value && reload())
watch(
  () => [repo.value?.root, ctx.sessionId.value],
  () => !pick.value && reload(),
)
// A turn that ended may have written more.
watch(
  () => Object.values(chat.processingByTab || {}).filter(Boolean).length,
  (now, before) => now < before && !pick.value && reload(),
)

function openRow(row) {
  const list = parts.value.flatMap((part) => part.groups.flatMap((group) => group.rows)).map(({ path, creature, root }) => ({ path, creature, root }))
  const at = list.findIndex((item) => item.path === row.path)
  ctx.openSide("diff", { ...list[at], list, at })
}

function openFile({ path, folder }) {
  if (!pick.value) return ctx.openSide("file", { path, scope: { session: ctx.sessionId.value, creature: folder.creature } })
  void about.ask({ path, machine: folder.node })
}

function showRepo(part, { root }) {
  who.value = ""
  ctx.openSide("files", { repo: { creature: part.creature, root }, back: { kind: "files", payload: props.payload } })
}
</script>
