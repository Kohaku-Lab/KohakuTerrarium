/** The one line that installs KT on a computer, for each kind of system. */

const RELEASE = "https://github.com/Kohaku-Lab/KohakuTerrarium/releases/download/manifests-stable"

export const INSTALL = [
  { system: "Windows (PowerShell)", command: `irm ${RELEASE}/install.ps1 | iex` },
  { system: "Linux, macOS", command: `curl -fsSL ${RELEASE}/install.sh | sh` },
]
/** Opens the installed KT in the browser there. */
export const OPEN_COMMAND = "kt web"
