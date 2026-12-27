/**
 * What `/get/` on this site hands on, for computers that do not reach GitHub: lists, installers and packages, all
 * small. Nobody else's files are here, and nothing that the marketplace does not name.
 */
const GITHUB = 'https://github.com/Kohaku-Lab/KohakuTerrarium/releases/download'
export const MARKET = 'https://raw.githubusercontent.com/Kohaku-Lab/TerrariumMarket/main/registry.yaml'
export const CHANNELS = ['stable', 'beta', 'nightly']
/** The files of the release `manifests-CHANNEL` that are handed on. */
export const RELEASE_FILES = ['install.sh', 'install.ps1', 'shell.json']
const RELEASE = /^releases\/(stable|beta|nightly)\/(?:(?:stable|beta|nightly|shell)\.json|install\.(?:sh|ps1)|kt-runtime-[\w-]+\.(?:tar\.gz|zip)\.sha256|kt-parts-[\w-]+\.txt|kt-bootstrap-[\w-]+\.(?:tar\.gz|zip))$/

const PYPI_FILES = 'https://files.pythonhosted.org/packages/'
/** KT's own files at PyPI, which mirrors get later. */
const OWN = /^wheels\/[0-9a-f]{2}\/[0-9a-f]{2}\/[0-9a-f]{60}\/kohakuterrarium-[\w.]+(?:-py3-none-any\.whl|\.tar\.gz)$/

/** Where the file at `name` below `/get/` comes from, or null. The packages are not here: they are of `copies.mjs`. */
export function sourceOf(name) {
  if (name === 'market/registry.yaml') return MARKET
  if (name === 'models/api.json') return 'https://models.dev/api.json'
  if (OWN.test(name)) return PYPI_FILES + name.slice('wheels/'.length)
  if (/^stickers\/[\w.-]+\/[\w.-]+\.zip$/.test(name)) return `${GITHUB}/stickers-${name.slice('stickers/'.length)}`
  return RELEASE.test(name) ? `${GITHUB}/manifests-${name.slice('releases/'.length)}` : null
}

/** Mirrors of PyPI: they keep each file under the path it has there. */
const PYPI = { aliyun: 'https://mirrors.aliyun.com/pypi/packages/', tuna: 'https://pypi.tuna.tsinghua.edu.cn/packages/', tencent: 'https://mirrors.cloud.tencent.com/pypi/packages/', huawei: 'https://repo.huaweicloud.com/repository/pypi/packages/' }
export const INDEX_TYPE = 'application/vnd.pypi.simple.v1+json'
/** What pip before 22.2 understands. */
export const OLD_INDEX_TYPE = 'text/html'

/** The page of PyPI's index that `pypi/MIRROR/NAME` asks for, and the files of that mirror, or KT's own from here; or null. */
export function pageOf(name) {
  const [, mirror, library] = name.match(/^pypi\/(\w+)\/([a-z0-9][\w.-]*)$/i) || []
  if (!Object.hasOwn(PYPI, mirror || '')) return null
  const project = library.toLowerCase().replace(/[-_.]+/g, '-')
  return { page: `https://pypi.org/simple/${project}/`, files: project === 'kohakuterrarium' ? 'https://terrarium.kohaku-lab.org/get/wheels/' : PYPI[mirror] }
}

/** That page with the files of a mirror. The checksums stay those of PyPI; metadata beside the files, which most mirrors do not have, is not offered. */
export const withFiles = (text, files) => text.replaceAll(PYPI_FILES, files).replace(/"(?:core-metadata|data-dist-info-metadata)":\s*(?:\{[^{}]*\}|true|false|null),?\s*| data-(?:core|dist-info)-metadata="[^"]*"/g, '')

/** What a file is served as; a script is shown and not saved. */
export function typeOf(name) {
  if (name.endsWith('.json')) return 'application/json; charset=utf-8'
  if (/\.(zip|tar\.gz|whl)$/.test(name)) return 'application/octet-stream'
  return 'text/plain; charset=utf-8'
}
