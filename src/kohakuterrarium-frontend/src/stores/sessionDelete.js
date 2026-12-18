import { defineStore } from "pinia"

/** The saved session deleted last in this window, for lists that keep their own copy of it. */
export const useSessionDeleteStore = defineStore("sessionDelete", {
  state: () => ({ completed: null }),
})
