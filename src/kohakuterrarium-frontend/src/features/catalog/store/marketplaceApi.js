/**
 * Marketplace HTTP wrappers — thin axios pass-throughs to
 * /api/catalog/marketplace/*.
 *
 * Lives separately from platform/api/api.js because that file is already
 * 1132 lines + the per-host axios interceptor wiring (active-host
 * router) means we get the right baseURL automatically without any
 * extra ceremony here.  Re-uses the same axios instance via the
 * default export.
 */

import api from "@/platform/api/api"
import { SLOW_READ_TIMEOUT_MS } from "@/platform/api/apiDeadlines"

const PREFIX = "/catalog/marketplace"

// These requests may refetch every configured source in turn, 20 s each at most.
const SOURCE_FETCH = { timeout: SLOW_READ_TIMEOUT_MS }

export const marketplaceAPI = {
  /** List every package across configured sources. */
  async listPackages() {
    const { data } = await api.get(`${PREFIX}/packages`, SOURCE_FETCH)
    return data
  },

  /** Detail view for one package (newest non-yanked version resolved). */
  async getPackage(name) {
    const { data } = await api.get(`${PREFIX}/packages/${encodeURIComponent(name)}`, SOURCE_FETCH)
    return data
  },

  /** Filter + search across all sources. */
  async search({ q = "", tag = null, author = null } = {}) {
    const params = {}
    if (q) params.q = q
    if (tag) params.tag = tag
    if (author) params.author = author
    const { data } = await api.get(`${PREFIX}/search`, { params, ...SOURCE_FETCH })
    return data
  },

  /** Force cache bust + re-fetch.  Backend returns {ok, packages}. */
  async refresh() {
    const { data } = await api.post(`${PREFIX}/refresh`, undefined, SOURCE_FETCH)
    return data
  },

  /** Configured source list. */
  async listSources() {
    const { data } = await api.get(`${PREFIX}/sources`)
    return data
  },

  /** Add a source — body: {url, alias?}.  Admin-gated on multi-user hosts. */
  async addSource({ url, alias = null }) {
    const { data } = await api.post(`${PREFIX}/sources`, { url, alias })
    return data
  },

  /** Remove a source by URL or alias.  Admin-gated on multi-user hosts. */
  async removeSource(target) {
    // Backend exposes ``?target=...`` rather than a path param
    // because URL sources contain slashes that don't serialize
    // cleanly into a path even with FastAPI's ``{x:path}`` catch-
    // all.  Aliases work in either shape; URLs only via query.
    const { data } = await api.delete(`${PREFIX}/sources`, { params: { target } })
    return data
  },

  /**
   * Install by spec (@name / @name@version / @source/name / git URL / zip / local path).
   *
   * Routes through ``install_package_spec`` on the backend, which
   * dispatches by spec shape: ``@``-form goes through the marketplace
   * resolver + ref-pinned clone; everything else falls through to
   * ``install_package``.  ``editable`` is honored only for local
   * paths (backend rejects ``editable`` on marketplace specs).
   *
   * `onNode` is the machine that gets it, this one without.
   *
   * Blocks until the install completes; the caller is expected to
   * show its own progress indicator.
   */
  async install({ spec, name = null, editable = false, onNode = "_host" }) {
    // This POST blocks through the whole dependency install — no client timeout.
    const body = { spec, name, editable }
    if (onNode !== "_host") body.on_node = onNode
    const { data } = await api.post(`${PREFIX}/install`, body, { timeout: 0 })
    return data
  },

  /** Install the package in a zip file of this device on the machine `onNode`, this one without. */
  async installFile(file, { onNode = "_host" } = {}) {
    const { data } = await api.post(`${PREFIX}/install-file`, file, {
      params: { filename: file.name, ...(onNode !== "_host" && { on_node: onNode }) },
      headers: { "Content-Type": "application/zip" },
      timeout: 0,
    })
    return data
  },
}

export default marketplaceAPI
