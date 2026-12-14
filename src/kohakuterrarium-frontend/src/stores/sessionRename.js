import { defineStore } from "pinia"

export const useSessionRenameStore = defineStore("sessionRename", {
  state: () => ({ generation: 0, completed: null }),
})
