import { readLocalPref, writeLocalPref } from "@/platform/prefs/uiPrefs"

const owned = new Set([
  "_historyRequestSeqByTab",
  "_historyMutationSeqByTab",
  "_commandInventoryGenerationByTab",
  "_commandInventoryRequestByTab",
  "_commandInventoryFetchedAtByTab",
  "commandInventoryByTab",
  "commandInventoryRevisionByTab",
  "historyPageByTab",
])

export const chatNameActions = {
  retarget(oldName, newName) {
    if (!oldName || oldName === newName) return
    const boundKey = this.tabs[0]
    const oldKey = this._tabForSource(oldName)
    const newKey = oldKey === "root" ? "root" : newName
    if (this._rootSourceName === oldName) this._rootSourceName = newName
    if (this.sessionInfo.agentName === oldName) this.sessionInfo.agentName = newName
    if (oldKey === "root" && Object.hasOwn(this.modelByTab, oldName)) {
      this.modelByTab[newName] = this.modelByTab[oldName]
      delete this.modelByTab[oldName]
    }
    if (oldKey === "root" && newName !== "root") {
      this._endTabLifetime(newName)
      this._historyRequestSeqByTab[newName] = (this._historyRequestSeqByTab[newName] || 0) + 1
      this._historyMutationSeqByTab[newName] = (this._historyMutationSeqByTab[newName] || 0) + 1
      this._dropHistoryController(newName)
      this.invalidateCommandInventory(newName)
      for (const field of Object.keys(this.$state)) {
        if (
          field !== "modelByTab" &&
          !owned.has(field) &&
          (field.endsWith("ByTab") || ["tokenUsage", "unreadCounts"].includes(field))
        )
          delete this[field][newName]
      }
    }
    if (oldKey === "root" && Object.hasOwn(this.creatureIdsByTab, oldName)) {
      const { [oldName]: id, ...others } = this.creatureIdsByTab
      this.creatureIdsByTab = { ...others, [newName]: id }
    }
    if (oldKey !== newKey) {
      for (const key of [oldKey, newKey]) {
        this._endTabLifetime(key)
        this.invalidateCommandInventory(key)
        this._historyRequestSeqByTab[key] = (this._historyRequestSeqByTab[key] || 0) + 1
        this._historyMutationSeqByTab[key] = (this._historyMutationSeqByTab[key] || 0) + 1
      }
      this._dropHistoryController(oldKey)
      this._dropHistoryController(newKey)
      for (const field of Object.keys(this.$state)) {
        if (
          owned.has(field) ||
          !(field.endsWith("ByTab") || ["tokenUsage", "unreadCounts"].includes(field))
        )
          continue
        const bucket = this[field]
        if (!bucket) continue
        delete bucket[newKey]
        if (Object.hasOwn(bucket, oldKey)) {
          bucket[newKey] = bucket[oldKey]
          delete bucket[oldKey]
        }
      }
      const base = `kt.chat.draft.${this._instanceId}.`
      const draft = readLocalPref(`${base}${oldKey}`)
      // Another window of this browser may have moved it already.
      if (draft !== null) writeLocalPref(`${base}${newKey}`, draft)
      writeLocalPref(`${base}${oldKey}`, null)
      for (const job of Object.values(this.runningJobs)) if (job.tab === oldKey) job.tab = newKey
      for (const message of this.messagesByTab[newKey] || [])
        if (message.tab === oldKey) message.tab = newKey
      this.tabs = [...new Set(this.tabs.map((key) => (key === oldKey ? newKey : key)))]
      if (this.activeTab === oldKey) this.activeTab = newKey
      if (this.secondTab === oldKey) this.secondTab = newKey
      if (!this.tabs.includes(this.activeTab)) this.activeTab = this.tabs[0] || null
      this._rebuildMessageIndexes(newKey)
      this._saveTabs()
    }
    if (this._ws && boundKey !== this.tabs[0])
      this._connectTerrarium(this._instanceGraphId || this._instanceId, this._instanceGeneration, {
        allTabs: true,
      })
    else this._loadHistory(newKey, this._instanceGeneration)
  },
}
