/**
 * What the search field of the shell (Ctrl+K, the magnifier of a phone) keeps: whether it is
 * open, what is typed, and the commands that pages, composables and extensions register.
 * What it finds besides them is put together in `find/`.
 *
 * A command entry:
 *   {
 *     id: string,           // unique id
 *     label: string,        // visible title
 *     icon?: string,        // uno icon class, optional
 *     keywords?: string,    // extra searchable tokens
 *     handler: () => any,   // fired on commit
 *     shortcut?: string,    // shown in the row
 *   }
 */

import { defineStore } from "pinia"
import { ref } from "vue"

export const usePaletteStore = defineStore("palette", () => {
  const commands = ref(/** @type {Array<object>} */ ([]))
  const open = ref(false)
  const query = ref("")

  function register(cmd) {
    if (!cmd || !cmd.id || !cmd.handler) return
    const existing = commands.value.findIndex((c) => c.id === cmd.id)
    if (existing >= 0) {
      commands.value[existing] = { ...cmd }
    } else {
      commands.value = [...commands.value, { ...cmd }]
    }
  }

  function unregister(id) {
    commands.value = commands.value.filter((c) => c.id !== id)
  }

  function openPalette(initialQuery = "") {
    query.value = initialQuery
    open.value = true
  }

  function closePalette() {
    open.value = false
    query.value = ""
  }

  return {
    commands,
    open,
    query,
    register,
    unregister,
    openPalette,
    closePalette,
  }
})
