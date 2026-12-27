/**
 * Read the newest release from GitHub and write what the download page offers to `src/data/release.json`.
 * With `--candidate` the newest one before a release (`v3.0.0rc1`), and beside it the last release.
 * With `--without-mac` also when files for macOS are still to come: `later` names the products without them, and the
 * site says so until the next call finds them.
 */
import fs from 'node:fs/promises'

const REPOSITORY = 'Kohaku-Lab/KohakuTerrarium'
const IMAGE = 'kohaku-lab/kohakuterrarium'
// The names of the desktop app: a release also has `kt` as .deb and .rpm.
const FILES = [
  ['windows', 'exe', /_x64-setup\.exe$/],
  ['windows', 'msi', /_x64_en-US\.msi$/],
  ['macos', 'dmg', /_aarch64\.dmg$/],
  ['linux', 'appimage-x64', /_amd64\.AppImage$/],
  ['linux', 'appimage-arm64', /_aarch64\.AppImage$/],
  ['linux', 'deb-x64', /^KohakuTerrarium_.*_amd64\.deb$/],
  ['linux', 'deb-arm64', /^KohakuTerrarium_.*_arm64\.deb$/],
  ['linux', 'rpm-x64', /^KohakuTerrarium-.*\.x86_64\.rpm$/],
  ['linux', 'rpm-arm64', /^KohakuTerrarium-.*\.aarch64\.rpm$/],
]

async function read(url, headers = {}) {
  const response = await fetch(url, { headers })
  if (!response.ok) throw new Error(`${response.status} ${url}`)
  return response.json()
}

const missing = []

function describe(release, system, kind, pattern) {
  const asset = release.assets.find(({ name }) => pattern.test(name))
  if (!asset) {
    missing.push([system, kind])
    return null
  }
  if (!asset.digest?.startsWith('sha256:')) throw new Error(`${asset.name} has no SHA-256`)
  return { system, kind, name: asset.name, size: asset.size, sha256: asset.digest.slice(7), url: asset.browser_download_url }
}

const all = (await read(`https://api.github.com/repos/${REPOSITORY}/releases?per_page=100`)).filter((entry) => !entry.draft && /^v\d/.test(entry.tag_name))
const releases = all.filter((entry) => !entry.prerelease)
const candidate = process.argv.includes('--candidate') && all.find((entry) => /^v[\d.]+rc\d+$/.test(entry.tag_name))
if (process.argv.includes('--candidate') && !candidate) throw new Error('there is no candidate')
const latest = candidate || releases[0]
const android = [latest, ...releases].find((entry) => entry.assets.some(({ name }) => name.endsWith('.apk')))
const version = latest.tag_name.slice(1)

const { token } = await read(`https://ghcr.io/token?scope=repository:${IMAGE}:pull`)
await read(`https://ghcr.io/v2/${IMAGE}/manifests/${version}`, {
  authorization: `Bearer ${token}`,
  accept: 'application/vnd.oci.image.index.v1+json, application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.list.v2+json, application/vnd.docker.distribution.manifest.v2+json',
})

const channel = candidate ? 'beta' : 'stable'
const lists = `https://github.com/${REPOSITORY}/releases/download/manifests-${channel}`

// `/install.sh` of the site leads to these.
for (const name of ['install.sh', 'install.ps1']) {
  const url = `${lists}/${name}`
  if (!(await fetch(url, { method: 'HEAD' })).ok) throw new Error(`${url} is not there yet`)
}

// What the one line installs is in the list of the channel, not among the files of the release.
const list = await read(`${lists}/${channel}.json`)
const kt = list.releases.find((entry) => entry.version === version)
if (!kt?.artifacts.some(({ platform }) => platform === 'macos-arm64')) missing.push(['macos', 'kt'])
const files = FILES.map((file) => describe(latest, ...file)).filter(Boolean)
if (missing.length) {
  const said = `${latest.tag_name} has no file for ${missing.map(([, kind]) => kind).join(', ')}`
  if (missing.some(([system]) => system !== 'macos')) throw new Error(said)
  if (!process.argv.includes('--without-mac')) throw new Error(`${said}. To go on without macOS: --without-mac`)
  console.warn(`${said} yet: the site will say that macOS follows. Run this again once it is there.`)
}

const data = {
  version,
  published: latest.published_at.slice(0, 10),
  notes: latest.html_url,
  image: `ghcr.io/${IMAGE}:${version}`,
  ...(candidate && { stable: { version: releases[0].tag_name.slice(1), notes: releases[0].html_url } }),
  ...(missing.length && { later: missing.map(([, kind]) => (kind === 'kt' ? 'terminal' : 'app')) }),
  files,
  android: { version: android.tag_name.slice(1), ...describe(android, 'android', 'apk', /\.apk$/) },
}
await fs.writeFile(new URL('../src/data/release.json', import.meta.url), `${JSON.stringify(data, null, 2)}\n`)
console.log(`${version}, Android ${data.android.version}`)
