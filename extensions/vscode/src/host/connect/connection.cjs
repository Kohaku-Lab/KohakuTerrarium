/** The KT this window works with: found once, and again after it did not answer. */

const PAUSE_MS = 2000

class Connection {
  /** `find()` resolves to `{endpoint, token, version}` of a KT. */
  constructor(find, { now = Date.now } = {}) {
    this.find = find
    this.now = now
    this.finding = null
    this.failed = null
  }

  /** The connection; it is looked for only once at a time, and not over and over. */
  current() {
    if (this.failed && this.now() - this.failed.at < PAUSE_MS) return Promise.reject(this.failed.error)
    this.finding ??= this.find().then(
      (found) => {
        this.failed = null
        return found
      },
      (error) => {
        this.finding = null
        this.failed = { error, at: this.now() }
        throw error
      },
    )
    return this.finding
  }

  /** `connection` did not answer: look again for the next request. */
  async lost(connection) {
    const mine = this.finding
    if (mine && (await mine.catch(() => null)) === connection && this.finding === mine) this.finding = null
  }

  /** Forget everything, for a look at the user's word. */
  again() {
    this.finding = this.failed = null
  }
}

module.exports = { Connection }
