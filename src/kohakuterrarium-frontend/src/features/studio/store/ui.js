import { defineStore } from "pinia"
import { ref } from "vue"

/** What Studio remembers of its own look: the widths of the side columns, per editor frame. */

const COL_KEY = "studio:column-widths"

function loadCols() {
  try {
    const raw = localStorage.getItem(COL_KEY)
    return raw ? JSON.parse(raw) : {}
  } catch {
    return {}
  }
}

function saveCols(map) {
  try {
    localStorage.setItem(COL_KEY, JSON.stringify(map))
  } catch {
    /* noop */
  }
}

export const useStudioUiStore = defineStore("studio-ui", () => {
  const columnWidths = ref(loadCols())

  function getColumns(frameId, defaults = { left: 220, right: 320 }) {
    return columnWidths.value[frameId] ?? { ...defaults }
  }

  function setColumns(frameId, widths) {
    columnWidths.value = { ...columnWidths.value, [frameId]: widths }
    saveCols(columnWidths.value)
  }

  return { columnWidths, getColumns, setColumns }
})
