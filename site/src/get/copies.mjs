/** The copies of the packages in the marketplace, one archive for each version. */
const ENTRY = /^ {2}- name: ['"]?([\w.-]+)['"]?\s*$/
const REPO = /^ {4}repo: ['"]?https:\/\/github\.com\/([\w.-]+\/[\w.-]+?)(?:\.git)?['"]?\s*$/
const TAG = /^ {6}- tag: ['"]?([\w.+-]+)['"]?\s*$/
const COMMIT = /^ {8}commit: ['"]?([0-9a-f]{40})['"]?\s*$/

/** `[{ name, repo, tag, commit }]`, the last one where the marketplace knows it, of `registry.yaml`, as `scripts/build_index.mjs` of the marketplace writes it. */
export function versionsIn(text) {
  const found = []
  let name = ''
  let repo = ''
  for (const line of text.split('\n')) {
    const [entry, address, tag, commit] = [ENTRY, REPO, TAG, COMMIT].map((pattern) => line.match(pattern)?.[1])
    if (entry) [name, repo] = [entry, '']
    if (address) repo = address
    if (tag && name && repo) found.push({ name, repo, tag, commit: '' })
    if (commit && found.at(-1)?.name === name) found.at(-1).commit = commit
  }
  return found
}

const refOf = ({ tag, commit }) => commit || tag
/** The name KT asks for: the repository, and the commit or the tag that `kt install` takes. */
export const keyOf = (version) => `https://github.com/${version.repo}@${refOf(version)}`
export const archiveOf = ({ repo, tag, commit }) => `https://codeload.github.com/${repo}/zip/${commit || `refs/tags/${encodeURIComponent(tag)}`}`
export const fileOf = (version) => `${version.name}/${refOf(version)}.zip`

export async function sha256(bytes) {
  const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes))
  return [...digest].map((byte) => byte.toString(16).padStart(2, '0')).join('')
}
