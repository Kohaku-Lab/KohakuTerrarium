/**
 * Editor store — open files, active path, dirty buffers, file tree.
 *
 * Per-scope. Two attach tabs each have their own open-file set so
 * closing a file on creature A doesn't close it on creature B. The
 * v1 page-routed flow lands on the ``editor:default`` singleton, so
 * existing callers (legacy editor page) see no behavioural change.
 *
 * A file with unsaved text is kept on this device and open again after a reload.
 */

import { defineStore, getActivePinia } from "pinia"
import { getCurrentInstance } from "vue"

import { injectScope, disposeScopeStore, registerScopeDisposer } from "@/platform/scope/useScope"
import { THIS_SERVER, filesAt } from "@/features/session/model/files/filesAt"
import { registerUnsaved } from "@/platform/pageVersion/unsavedWork"
import { keepWork, readKept } from "@/platform/prefs/keptWork"

registerUnsaved("files", () =>
  Object.entries(getActivePinia()?.state.value || {}).some(
    ([id, state]) =>
      id.startsWith("editor:") &&
      Object.values(state.openFiles || {}).some(
        (file) => file.dirty && (file.keptRevision ?? -1) !== file.revision,
      ),
  ),
)

const _keptKey = (storeId) => `kt.v2.files.drafts.${storeId.slice("editor:".length)}`
const _isKeptFile = (file) =>
  [file?.content, file?.diskContent, file?.node].every((part) => typeof part === "string")

/** Keep the unsaved text of `path` on this device, or drop what it holds of a saved or closed file. */
function _keep(store, path) {
  const file = store.openFiles[path]
  const { content, diskContent = "", language = "", node = THIS_SERVER } = file || {}
  const entry = file?.dirty ? { content, diskContent, language, node } : null
  if (keepWork(_keptKey(store.$id), path, entry) && entry) file.keptRevision = file.revision
}

/** The open files a new store of `storeId` starts with. */
function _keptFiles(storeId) {
  const kept = Object.entries(readKept(_keptKey(storeId), _isKeptFile))
  const state = { dirty: true, revision: 0, keptRevision: 0, saveError: "", conflict: false }
  return Object.fromEntries(kept.map(([path, file]) => [path, { ...file, ...state }]))
}

const _treeRequests = new WeakMap()

function _treeRequestsFor(store) {
  let state = _treeRequests.get(store)
  if (!state) {
    state = { generation: 0, nodes: new WeakMap() }
    _treeRequests.set(store, state)
  }
  return state
}

/** Walk the file-tree dict by ``path``, return the node or null. */
function _findNode(root, path) {
  if (!root) return null
  if (root.path === path) return root
  for (const child of root.children || []) {
    const hit = _findNode(child, path)
    if (hit) return hit
  }
  return null
}

/** Whether the file at `path` holds neither what `file` was read from nor `text`. */
async function _changedOnDisk(file, path, text) {
  if (file.diskContent == null) return false
  try {
    const { content } = await filesAt(file.node).readFile(path)
    return typeof content === "string" && content !== file.diskContent && content !== text
  } catch {
    // A file that is gone or cannot be read holds nothing to lose; the write says what is wrong.
    return false
  }
}

const _saveQueues = new WeakMap()
const _fileRequests = new WeakMap()

function _filesFor(store) {
  let state = _fileRequests.get(store)
  if (!state) {
    state = { reads: new Map(), selected: null, disposed: false }
    _fileRequests.set(store, state)
  }
  return state
}

const _editorStoreOptions = {
  state: () => ({
    /** @type {Record<string, {content: string, dirty: boolean, language: string}>} */
    openFiles: {},
    /** @type {string|null} */
    activeFilePath: null,
    /** @type {object|null} */
    treeData: null,
    /** @type {string} */
    treeRoot: "",
    /** The machine that holds the tree and the files opened from it. */
    node: THIS_SERVER,
    /** Why the last tree load failed, or "". */
    treeError: "",
    loading: false,
  }),

  getters: {
    activeFile: (state) => (state.activeFilePath ? state.openFiles[state.activeFilePath] : null),
    openFilePaths: (state) => Object.keys(state.openFiles),
    hasDirtyFiles: (state) => Object.values(state.openFiles).some((f) => f.dirty),
  },

  actions: {
    /**
     * Open `path` of the machine `node`, by default the one the tree shows. The file at
     * the same path of another machine is closed first, unless it has changes.
     */
    async openFile(path, node = this.node) {
      const state = _filesFor(this)
      const other = this.openFiles[path]
      if (other && !other.dirty && (other.node || THIS_SERVER) !== node) this.closeFile(path)
      state.selected = path
      if (this.openFiles[path]) {
        this.activeFilePath = path
        return
      }
      const prior = state.reads.get(path)
      if (prior) return prior.promise
      const request = {}
      state.reads.set(path, request)
      this.loading = true
      request.promise = (async () => {
        try {
          const data = await filesAt(node).readFile(path)
          if (state.disposed || state.reads.get(path) !== request || this.openFiles[path]) return
          this.openFiles[path] = {
            content: data.content,
            dirty: false,
            language: data.language || "",
            revision: 0,
            diskContent: data.content,
            saveError: "",
            conflict: false,
            node,
          }
          if (state.selected === path) this.activeFilePath = path
        } catch (err) {
          if (!state.disposed && state.reads.get(path) === request)
            console.error("Failed to open file:", err)
        } finally {
          if (state.reads.get(path) === request) state.reads.delete(path)
          this.loading = state.reads.size > 0
        }
      })()
      return request.promise
    },

    selectFile(path) {
      _filesFor(this).selected = path
      this.activeFilePath = path
    },

    closeFile(path) {
      const state = _filesFor(this)
      state.reads.delete(path)
      if (state.selected === path) state.selected = null
      this.loading = state.reads.size > 0
      delete this.openFiles[path]
      if (this.activeFilePath === path) {
        const remaining = Object.keys(this.openFiles)
        this.activeFilePath = remaining.length ? remaining[remaining.length - 1] : null
      }
      _keep(this, path)
    },

    /**
     * Write an open file. When something else changed it on disk since it was read, it is
     * flagged `conflict` and left as it is; saving again writes over that change.
     */
    async saveFile(path) {
      const file = this.openFiles[path]
      if (!file) return
      const submittedText = file.content
      const revision = file.revision || 0
      const requests = _filesFor(this)
      requests.reads.delete(path)
      this.loading = requests.reads.size > 0
      let queue = _saveQueues.get(this)
      if (!queue) {
        queue = new Map()
        _saveQueues.set(this, queue)
      }
      const previous = queue.get(path) || Promise.resolve()
      const pending = previous.then(async () => {
        try {
          if (!file.conflict && (await _changedOnDisk(file, path, submittedText))) {
            file.conflict = true
            file.saveError = ""
            return
          }
          await filesAt(file.node).writeFile(path, submittedText)
          if (this.openFiles[path] === file) {
            file.dirty = (file.revision || 0) !== revision || file.content !== submittedText
            file.diskContent = submittedText
            file.saveError = ""
            file.conflict = false
            _keep(this, path)
          }
        } catch (err) {
          console.error("Failed to save file:", err)
          if (this.openFiles[path] === file)
            file.saveError = err?.response?.data?.detail || err?.message || String(err)
        }
      })
      queue.set(path, pending)
      try {
        await pending
      } finally {
        if (queue.get(path) === pending) queue.delete(path)
      }
    },

    markEdited(path, expected = null) {
      const file = this.openFiles[path]
      if (!file || (expected && file !== expected)) return
      file.revision = (file.revision || 0) + 1
      file.dirty = true
    },

    updateContent(path, content, expected = null) {
      const file = this.openFiles[path]
      if (!file || (expected && file !== expected)) return
      file.content = content
      this.markEdited(path, file)
      _keep(this, path)
    },

    async refreshTree() {
      const state = _treeRequestsFor(this)
      const generation = ++state.generation
      const root = this.treeRoot
      const node = this.node
      const isCurrent = () =>
        state.generation === generation && this.treeRoot === root && this.node === node
      if (!root) return
      try {
        // Lazy: load the root + immediate children only.  Each
        // directory child carries ``has_children`` for the expand
        // chevron; deeper levels are fetched on click via
        // ``expandTreeNode``.
        const fetched = await filesAt(node).getTree(root, 1)
        if (isCurrent()) {
          this.treeData = fetched
          this.treeError = ""
        }
      } catch (err) {
        if (isCurrent()) {
          console.error("Failed to refresh tree:", err)
          this.treeError = err?.response?.data?.detail || err?.message || String(err)
        }
      }
    },

    /** Show the tree of the folder `path` on the machine `node`. */
    setTreeRoot(path, node = THIS_SERVER) {
      if (this.treeRoot !== path || this.node !== node) {
        this.treeData = null
        this.treeError = ""
      }
      this.treeRoot = path
      this.node = node
      this.refreshTree()
    },

    /**
     * Lazy-load children for one directory node.  Walks ``treeData``
     * by ``path`` and replaces the matching node's ``children`` with
     * the freshly-fetched subtree.  No-op if the path is missing.
     */
    async expandTreeNode(path) {
      const tree = this.treeData
      const target = _findNode(tree, path)
      if (!target) return
      const state = _treeRequestsFor(this)
      const generation = state.generation
      const root = this.treeRoot
      const request = {}
      state.nodes.set(target, request)
      const isCurrent = () =>
        state.generation === generation &&
        this.treeRoot === root &&
        this.treeData === tree &&
        state.nodes.get(target) === request &&
        _findNode(tree, path) === target
      try {
        const fetched = await filesAt(this.node).getTree(path, 1)
        if (isCurrent()) {
          target.children = fetched.children || []
          target.has_children = fetched.has_children
        }
      } catch (err) {
        if (isCurrent()) console.error("Failed to expand tree node:", err)
      } finally {
        if (state.nodes.get(target) === request) state.nodes.delete(target)
      }
    },

    /** Refresh clean buffers after external file changes. */
    async refreshFile(path) {
      if (!this.openFiles[path] || this.openFiles[path].dirty) return
      return this.revertFile(path)
    },

    /**
     * Bring an open buffer in line with the file on disk: a clean buffer
     * reloads; a dirty one whose file changed since it was read or saved
     * is flagged `conflict` (kept as typed until the user reverts or saves),
     * or counts as saved when the file holds the same text.
     */
    async syncFromDisk(path) {
      const file = this.openFiles[path]
      if (!file) return
      if (!file.dirty) return this.refreshFile(path)
      try {
        const data = await filesAt(file.node).readFile(path)
        if (this.openFiles[path] !== file || !file.dirty) return
        if (file.diskContent == null || data.content === file.diskContent) return
        if (data.content !== file.content) return void (file.conflict = true)
        Object.assign(file, { diskContent: data.content, dirty: false, conflict: false })
        _keep(this, path)
      } catch (err) {
        console.error("Failed to check file on disk:", err)
      }
    },

    /**
     * Bring an open file in line after a change of it was taken back on disk. Unsaved
     * text goes on as `kept.text`, what the server made of it, unless the user typed
     * on since `kept.revision`; then the file is flagged `conflict`.
     */
    async afterUndo(path, kept = null) {
      const file = this.openFiles[path]
      if (!file) return
      if (!kept) return this.syncFromDisk(path)
      if (kept.text == null) return
      if (this.openFiles[path] !== file || (file.revision || 0) !== (kept.revision || 0)) {
        file.conflict = true
        return
      }
      file.content = kept.text
      file.revision = (file.revision || 0) + 1
      try {
        const { content } = await filesAt(file.node).readFile(path)
        if (this.openFiles[path] === file) file.diskContent = content
      } catch (err) {
        console.error("Failed to read file after undo:", err)
      }
      if (this.openFiles[path] === file) _keep(this, path)
    },

    async revertFile(path) {
      const file = this.openFiles[path]
      if (!file) return
      const revision = file.revision || 0
      const state = _filesFor(this)
      const request = {}
      state.reads.set(path, request)
      try {
        const saving = _saveQueues.get(this)?.get(path)
        if (saving) await saving
        if (state.disposed || state.reads.get(path) !== request) return
        const data = await filesAt(file.node).readFile(path)
        if (
          !state.disposed &&
          state.reads.get(path) === request &&
          this.openFiles[path] === file &&
          (file.revision || 0) === revision
        ) {
          file.content = data.content
          file.dirty = false
          file.revision = revision + 1
          file.diskContent = data.content
          file.saveError = ""
          file.conflict = false
          _keep(this, path)
        }
      } catch (err) {
        if (!state.disposed && state.reads.get(path) === request)
          console.error("Failed to revert file:", err)
      } finally {
        if (state.reads.get(path) === request) state.reads.delete(path)
        this.loading = state.reads.size > 0
      }
    },
  },
}

const _editorFactories = new Map()

function _factoryFor(scope) {
  const key = scope || "default"
  let useFn = _editorFactories.get(key)
  if (!useFn) {
    const id = `editor:${key}`
    const state = () => {
      const openFiles = _keptFiles(id)
      const activeFilePath = Object.keys(openFiles).at(-1) ?? null
      return { ..._editorStoreOptions.state(), openFiles, activeFilePath }
    }
    useFn = defineStore(id, { ..._editorStoreOptions, state })
    _editorFactories.set(key, useFn)
    if (scope) {
      registerScopeDisposer(scope, (pinia) => {
        try {
          const store = useFn(pinia)
          const state = _treeRequests.get(store)
          if (state) state.generation++
          _treeRequests.delete(store)
          const files = _fileRequests.get(store)
          if (files) {
            files.disposed = true
            files.reads.clear()
          }
          disposeScopeStore(store, pinia)
        } catch {
          /* swallow */
        }
        _editorFactories.delete(key)
      })
    }
  }
  return useFn
}

export function useEditorStore(scope) {
  if (scope !== undefined) return _factoryFor(scope)()
  if (getCurrentInstance()) return _factoryFor(injectScope())()
  return _factoryFor(null)()
}
