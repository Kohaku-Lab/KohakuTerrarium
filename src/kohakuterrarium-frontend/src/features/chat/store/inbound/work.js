/**
 * Whether a creature works, as the server says it. Each word of it has a number, `work_at`,
 * that grows with every change, so that a history read late takes nothing back. A server
 * that sends no number is guessed at by its frames.
 */

export const workActions = {
  /** Show the last word of the server; `guess` where it gave none. */
  _seeWork(tab, guess = false) {
    this.processingByTab[tab] = this._workByTab[tab]?.on ?? guess
  },

  /** Show at once that a creature begins, before the server says so. */
  _expectWork(tab) {
    this.processingByTab[tab] = true
    this._workByTab[tab] = { at: 0, ...this._workByTab[tab], expected: true }
  },

  /**
   * Take in a word of the server unless a newer one is known; false when `data` has none.
   * `asked`: a history or a new connection gave it, which may not know yet of what is on
   * its way to the creature.
   */
  _takeWork(tab, { work_at: at, processing, is_processing: works }, { asked = false } = {}) {
    if (typeof at !== "number") return false
    const known = this._workByTab[tab] || { at: 0 }
    if (asked && known.expected && (!known.at || at === known.at)) return true
    if (at >= known.at) this._workByTab[tab] = { on: (processing ?? works) === true, at }
    if (!this._workByTab[tab].expected) this._seeWork(tab)
    return true
  },

  /** Take in that a creature began or stopped, which no frame of a turn tells. */
  _handleWork(tab, data, options) {
    const worked = this.processingByTab[tab]
    if (!this._takeWork(tab, data, options)) return
    if (worked && !this.processingByTab[tab]) {
      this.branchOperationByTab[tab] = null
      this._finishStream(tab, { keepProcessing: true })
      this._finishQueuedFollowUpHold(tab)
      this._scheduleBranchResync(tab)
    }
    this._publishWorkSnapshot(tab)
  },

  /** Take in what the server says as the chat connects. */
  _greetWork(tab, data) {
    if (typeof data.work_at !== "number") return
    // It is of the creature that runs now, whatever an earlier one said.
    if (data.work_at < this._workByTab[tab]?.at) delete this._workByTab[tab]
    if (tab in this.processingByTab) this._handleWork(tab, data, { asked: true })
    // Nothing was heard of it: `noteWork` is to come, with its jobs.
    else this._workByTab[tab] = { on: data.processing === true, at: data.work_at }
  },

  /** Take in what a page of the history says; one that cannot know says null. */
  _readWork(tab, payload) {
    if (this._takeWork(tab, payload, { asked: true })) return
    this.processingByTab[tab] = payload.is_processing ?? this.processingByTab[tab] === true
  },

  /** Take in what the whole history of a creature says. A server without numbers ends the
   *  mark by its frames alone. */
  _readWorkOfWhole(tab, data) {
    if (this._takeWork(tab, data || {}, { asked: true })) return this._publishWorkSnapshot(tab)
    if (typeof data?.is_processing !== "boolean") return
    if (data.is_processing) this.processingByTab[tab] = true
    this._publishWorkSnapshot(tab, data.is_processing)
  },
}
