import { computed, ref, watch } from "vue"

import { LISTED_IN, LISTS, STUDIO_ROOT, rootOf } from "@/features/shell/touch/roots"
import { useStudioRoute } from "@/features/studio/app/useOpenStudio"
import { setAppMode, useAppMode } from "@/state/tabs/useAppMode"
import { useShellKind } from "@/platform/device/useShellKind"
import { HOME } from "@/platform/navigation/stack"
import { useTabsStore } from "@/state/tabs/tabs"

const isList = (id) => LISTS.includes(id)

/**
 * What the touch shell shows where. In one column `main` is the active page.
 * In two (`two`) the left holds one of the session lists (`list`) and `main`
 * the active page, or null while a list itself is active; with `studio` both are Studio's, and
 * while something is open there (`making`) it has the whole width. `go` opens a main page; a list then changes the left and leaves the session open. History may
 * be asked for one `project`, or with "" for all.
 */
export function useColumns() {
  const tabs = useTabsStore()
  const { columns } = useShellKind()
  const two = computed(() => columns.value === 2)
  const { inStudio } = useAppMode()
  const { route } = useStudioRoute()
  const making = computed(() => inStudio.value && route.value.view !== "overview")
  const listId = ref(HOME)
  const lastOpened = ref(null)

  watch(
    () => tabs.activeId,
    (id) => {
      if (isList(id)) listId.value = id
      else if (id && !rootOf(id)) lastOpened.value = id
    },
    { immediate: true, flush: "sync" },
  )

  const main = computed(() => (two.value && isList(tabs.activeId) ? null : tabs.activeTab))

  function go({ id, kind, project }) {
    if (id === STUDIO_ROOT.id) return void setAppMode("studio")
    setAppMode("terrarium")
    const page = project === undefined ? { id, kind } : { id, kind, project }
    if (!two.value || !isList(id)) return void tabs.openTab(page)
    listId.value = id
    const beside = rootOf(tabs.activeId) ? lastOpened.value : tabs.activeId
    if (project !== undefined || !tabs.isOpen(beside)) tabs.openTab(page)
    if (tabs.isOpen(beside)) tabs.activateTab(beside)
  }

  return {
    two,
    studio: inStudio,
    making,
    main,
    list: computed(() => tabs.byId[listId.value] || { id: listId.value, kind: listId.value }),
    /** The main page the bar marks. */
    current: computed(() => {
      if (inStudio.value) return STUDIO_ROOT.id
      const id = tabs.activeId
      if (!two.value || (rootOf(id) && !isList(id))) return id
      return LISTED_IN[tabs.activeTab?.kind] || listId.value
    }),
    go,
  }
}
