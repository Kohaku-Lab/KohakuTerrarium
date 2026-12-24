/**
 * Conversations shown somewhere else than in the session's own chat columns,
 * such as in the nodes of the graph. They count as read and keep their history
 * loaded while they are shown, and leave the active conversation as it is.
 */

export const shownTabActions = {
  /** Show `tab`; the returned function ends it. */
  showTab(tab) {
    this._addTab(tab)
    this.shownTabs.push(tab)
    delete this.unreadCounts[tab]
    this.ensureVisibleHistory(tab)
    return () => {
      const at = this.shownTabs.indexOf(tab)
      if (at !== -1) this.shownTabs.splice(at, 1)
    }
  },
}
