import { computed, ref, watch } from "vue"

import { LISTED_IN, LISTS, rootOf } from "@/features/shell/touch/model/roots"
import { useShellKind } from "@/platform/device/useShellKind"
import { HOME } from "@/platform/navigation/stack"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"

const isList = (id) => LISTS.includes(id)

/**
 * What the touch shell shows where. In one column `main` is the active page.
 * In two (`two`) the left holds one of the session lists (`list`) and `main`
 * the active page, or null while a list itself is active. `go` opens a main
 * page from the bar; a list then changes the left and leaves the session open.
 */
export function useColumns() {
  const tabs = useTabsStore()
  const { columns } = useShellKind()
  const two = computed(() => columns.value === 2)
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

  function go({ id, kind }) {
    if (!two.value || !isList(id)) return void tabs.openTab({ id, kind })
    listId.value = id
    if (!rootOf(tabs.activeId)) return
    if (tabs.isOpen(lastOpened.value)) tabs.activateTab(lastOpened.value)
    else tabs.openTab({ id, kind })
  }

  return {
    two,
    main,
    list: computed(() => ({ id: listId.value, kind: listId.value })),
    /** The main page the bar marks. */
    current: computed(() => {
      const id = tabs.activeId
      if (!two.value || (rootOf(id) && !isList(id))) return id
      return LISTED_IN[tabs.activeTab?.kind] || listId.value
    }),
    go,
  }
}
