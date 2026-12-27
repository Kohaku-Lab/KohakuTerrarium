/** The copies of the packages in the marketplace, one archive for each version it names by a commit. */
const ENTRY = /^ {2}- name: ['"]?([\w.-]+)['"]?\s*$/
const REPO = /^ {4}repo: ['"]?https:\/\/github\.com\/([\w.-]+\/[\w.-]+?)(?:\.git)?['"]?\s*$/
const COMMIT = /^ {8}commit: ['"]?([0-9a-f]{40})['"]?\s*$/

/** `[{ name, repo, commit }]` of `registry.yaml`, as `scripts/build_index.mjs` of the marketplace writes it. */
export function versionsIn(text) {
  const found = []
  let name = ''
  let repo = ''
  for (const line of text.split('\n')) {
    const [entry, address, commit] = [ENTRY, REPO, COMMIT].map((pattern) => line.match(pattern)?.[1])
    if (entry) [name, repo] = [entry, '']
    if (address) repo = address
    if (commit && name && repo) found.push({ name, repo, commit })
  }
  return found
}

export const archiveOf = ({ repo, commit }) => `https://codeload.github.com/${repo}/zip/${commit}`
export const fileOf = ({ name, commit }) => `${name}/${commit}.zip`

export async function sha256(bytes) {
  const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes))
  return [...digest].map((byte) => byte.toString(16).padStart(2, '0')).join('')
}
