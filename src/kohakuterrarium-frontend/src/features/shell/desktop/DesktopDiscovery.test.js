import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/platform/i18n/i18n", () => ({
  useI18n: () => ({ t: (key) => key }),
}))

const { shimsApi } = vi.hoisted(() => ({
  shimsApi: { status: vi.fn(), install: vi.fn(), uninstall: vi.fn() },
}))
vi.mock("@/features/shell/desktop/appShimsApi", () => ({ appShimsAPI: shimsApi }))

import DesktopFirstRun from "@/features/shell/desktop/DesktopFirstRun.vue"
import DesktopStatusChip from "@/features/shell/desktop/DesktopStatusChip.vue"
import { setup } from "@/features/setup/state"
import { keepingAwake } from "@/features/shell/desktop/useKeepAwake"
import { resetShellSettings } from "@/platform/desktop/useShellSettings"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { openDesktopSettings } from "@/features/shell/desktop/desktopSettings"

const ElSwitch = {
  props: ["modelValue"],
  emits: ["change"],
  template:
    '<button class="switch" :data-on="modelValue" @click="$emit(\'change\', !modelValue)" />',
}
const ElButton = {
  emits: ["click"],
  template: "<button @click=\"$emit('click')\"><slot /></button>",
}
const stubs = { ElSwitch, "el-switch": ElSwitch, ElButton, "el-button": ElButton }

function shell(initial = {}) {
  let stored = {
    closeToTray: false,
    restorePopouts: true,
    summonShortcut: null,
    firstRunDismissed: false,
    ...initial,
  }
  const invoke = vi.fn(async (name, payload) => {
    if (name === "get_shell_settings") return stored
    if (name === "patch_shell_settings") {
      stored = { ...stored, ...payload.args[0] }
      return { ok: true, settings: stored }
    }
    if (name === "get_autostart") return false
    if (name === "set_autostart") return true
    return null
  })
  window.__TAURI_INTERNALS__ = { invoke }
  return invoke
}

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
  resetShellSettings()
  Object.values(shimsApi).forEach((fn) => fn.mockReset())
  shimsApi.status.mockRejectedValue(new Error("not configured"))
})

afterEach(() => {
  delete window.__TAURI_INTERNALS__
  resetShellSettings()
})

describe("DesktopStatusChip", () => {
  it("does not exist in a browser", async () => {
    const wrapper = mount(DesktopStatusChip)
    await flushPromises()
    expect(wrapper.find('[data-test="desktop-chip"]').exists()).toBe(false)
  })

  it("lists the desktop settings in its tooltip and marks a setup that was never finished", async () => {
    shell({ closeToTray: true, summonShortcut: "Ctrl+Shift+K" })
    const wrapper = mount(DesktopStatusChip)
    await flushPromises()

    const chip = wrapper.get('[data-test="desktop-chip"]')
    const lines = chip.attributes("title").split("\n")
    expect(lines[0]).toBe("desktop.chip.tooltip")
    expect(lines[1]).toBe("settings.desktop.trayTitle: desktop.chip.on")
    expect(lines[2]).toBe("settings.desktop.restoreTitle: desktop.chip.on")
    expect(lines[3]).toContain("Ctrl")
    expect(wrapper.find('[data-test="desktop-chip-dot"]').exists()).toBe(true)
  })

  it("loses the dot once the first-run card was dismissed, and says what is off or unset", async () => {
    shell({ firstRunDismissed: true, restorePopouts: false })
    const wrapper = mount(DesktopStatusChip)
    await flushPromises()
    expect(wrapper.find('[data-test="desktop-chip-dot"]').exists()).toBe(false)
    const lines = wrapper.get('[data-test="desktop-chip"]').attributes("title").split("\n")
    expect(lines[1]).toContain("desktop.chip.off")
    expect(lines[2]).toContain("desktop.chip.off")
    expect(lines[3]).toContain("desktop.chip.notSet")
  })

  it("shows a cup, not the sun of the theme, and says so first while it keeps the computer awake", async () => {
    shell()
    const wrapper = mount(DesktopStatusChip)
    await flushPromises()
    expect(wrapper.find(".i-carbon-screen").exists()).toBe(true)

    keepingAwake.value = true
    await flushPromises()
    const chip = wrapper.get('[data-test="desktop-chip"]')
    expect(wrapper.find(".i-carbon-cafe").exists()).toBe(true)
    expect(wrapper.find(".i-carbon-sun").exists()).toBe(false)
    expect(chip.attributes("title").split("\n").slice(0, 2)).toEqual([
      "desktop.chip.awake",
      "desktop.chip.tooltip",
    ])
    expect(chip.attributes("aria-label")).toBe("desktop.chip.awake")
    keepingAwake.value = false
  })

  it("opens the desktop section of the settings", async () => {
    shell()
    const wrapper = mount(DesktopStatusChip)
    await flushPromises()
    const target = document.createElement("div")
    target.id = "desktop-app-settings"
    target.scrollIntoView = vi.fn()
    document.body.append(target)

    await wrapper.get('[data-test="desktop-chip"]').trigger("click")
    const tabs = useTabsStore()
    expect(tabs.byId.settings).toMatchObject({ kind: "settings" })
    expect(tabs.focusedGroup.activeId).toBe("settings")
    await vi.waitFor(() => expect(target.scrollIntoView).toHaveBeenCalled())
    target.remove()
  })
})

describe("openDesktopSettings", () => {
  it("gives up quietly when the section never renders", async () => {
    vi.useFakeTimers()
    const frames = []
    vi.stubGlobal("requestAnimationFrame", (callback) => frames.push(callback))
    openDesktopSettings()
    let count = 0
    while (frames.length && count < 200) {
      frames.shift()()
      count += 1
    }
    expect(count).toBeGreaterThan(1)
    expect(count).toBeLessThan(200)
    vi.unstubAllGlobals()
    vi.useRealTimers()
  })
})

describe("DesktopFirstRun", () => {
  it("is absent in a browser and after it was dismissed", async () => {
    const browser = mount(DesktopFirstRun, { global: { stubs } })
    await flushPromises()
    expect(browser.find('[data-test="desktop-first-run"]').exists()).toBe(false)

    shell({ firstRunDismissed: true })
    const dismissed = mount(DesktopFirstRun, { global: { stubs } })
    await flushPromises()
    expect(dismissed.find('[data-test="desktop-first-run"]').exists()).toBe(false)
  })

  it("waits until a first session has answered", async () => {
    shell()
    Object.assign(setup, { view: { needed: true, fresh: false }, failed: false })
    const wrapper = mount(DesktopFirstRun, { global: { stubs } })
    const shown = () => wrapper.find('[data-test="desktop-first-run"]').exists()
    await flushPromises()
    expect(shown()).toBe(false)
    setup.view = { needed: false, fresh: true }
    await flushPromises()
    expect(shown()).toBe(false)
    setup.view = { needed: false, fresh: false }
    await flushPromises()
    expect(shown()).toBe(true)
    setup.view = null
  })

  it("changes settings in place and remembers that it was dismissed", async () => {
    const invoke = shell()
    const wrapper = mount(DesktopFirstRun, { global: { stubs } })
    await flushPromises()
    expect(wrapper.find('[data-test="desktop-first-run"]').exists()).toBe(true)

    await wrapper.get('[data-first-run="tray"] .switch').trigger("click")
    expect(invoke).toHaveBeenCalledWith("patch_shell_settings", { args: [{ closeToTray: true }] })
    await flushPromises()
    expect(wrapper.get('[data-first-run="tray"] .switch').attributes("data-on")).toBe("true")

    await wrapper.get('[data-first-run="autostart"] .switch').trigger("click")
    expect(invoke).toHaveBeenCalledWith("set_autostart", { args: [true] })

    await wrapper.get('[data-first-run="done"]').trigger("click")
    await flushPromises()
    expect(invoke).toHaveBeenCalledWith("patch_shell_settings", {
      args: [{ firstRunDismissed: true }],
    })
    expect(wrapper.find('[data-test="desktop-first-run"]').exists()).toBe(false)
  })

  it("opens the settings and counts as dismissed", async () => {
    const invoke = shell()
    const wrapper = mount(DesktopFirstRun, { global: { stubs } })
    await flushPromises()
    await wrapper.get('[data-first-run="open-settings"]').trigger("click")
    await flushPromises()
    expect(invoke).toHaveBeenCalledWith("patch_shell_settings", {
      args: [{ firstRunDismissed: true }],
    })
    expect(useTabsStore().byId.settings).toBeTruthy()
  })
})

const COMMANDS = ["kt", "kt-cli", "kt-tui"]

function shimsStatus(overrides = {}) {
  return {
    supported: true,
    commands: COMMANDS,
    installed: [],
    target_dir: "C:/kt/bin",
    on_path: false,
    ...overrides,
  }
}

function mountFirstRun() {
  return mount(DesktopFirstRun, { global: { stubs } })
}

describe("DesktopFirstRun terminal command", () => {
  beforeEach(() => {
    shimsApi.status.mockResolvedValue(shimsStatus())
  })

  it("shows the terminal command row when the local app supports it", async () => {
    shell()
    const wrapper = mountFirstRun()
    await flushPromises()
    expect(wrapper.find('[data-first-run="terminal"]').exists()).toBe(true)
    expect(wrapper.get('[data-first-run="terminal"] .switch').attributes("data-on")).toBe("false")
    wrapper.unmount()
  })

  it("keeps the terminal command off until the switch is clicked", async () => {
    shell()
    shimsApi.install.mockResolvedValue(shimsStatus({ installed: COMMANDS, on_path: true }))
    const wrapper = mountFirstRun()
    await flushPromises()
    expect(shimsApi.install).not.toHaveBeenCalled()

    await wrapper.get('[data-first-run="terminal"] .switch').trigger("click")
    await flushPromises()

    expect(shimsApi.install).toHaveBeenCalledWith({ addToPath: true })
    expect(wrapper.get('[data-first-run="terminal"] .switch').attributes("data-on")).toBe("true")
    expect(wrapper.find("[data-first-run-terminal-reopen]").text()).toBe(
      "settings.desktop.terminalReopen",
    )
    wrapper.unmount()
  })

  it("removes the commands when switched back off", async () => {
    shell()
    shimsApi.status.mockResolvedValue(shimsStatus({ installed: COMMANDS, on_path: true }))
    shimsApi.uninstall.mockResolvedValue(shimsStatus())
    const wrapper = mountFirstRun()
    await flushPromises()

    await wrapper.get('[data-first-run="terminal"] .switch').trigger("click")
    await flushPromises()

    expect(shimsApi.uninstall).toHaveBeenCalledWith({ removeFromPath: true })
    expect(wrapper.get('[data-first-run="terminal"] .switch').attributes("data-on")).toBe("false")
    wrapper.unmount()
  })

  it("shows the server's reason and stays off when installing fails", async () => {
    shell()
    shimsApi.install.mockRejectedValue({ response: { data: { detail: "read-only home" } } })
    const wrapper = mountFirstRun()
    await flushPromises()

    await wrapper.get('[data-first-run="terminal"] .switch').trigger("click")
    await flushPromises()

    expect(wrapper.find("[data-first-run-terminal-error]").text()).toBe("read-only home")
    expect(wrapper.get('[data-first-run="terminal"] .switch').attributes("data-on")).toBe("false")
    wrapper.unmount()
  })

  it("hides the terminal command row when the app does not support shims", async () => {
    shell()
    shimsApi.status.mockResolvedValue(shimsStatus({ supported: false }))
    const wrapper = mountFirstRun()
    await flushPromises()
    expect(wrapper.find('[data-first-run="terminal"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it("hides the terminal command row in source development", async () => {
    const invoke = vi.fn(async (name) => {
      if (name === "get_desktop_capabilities")
        return { surface: "desktop", protocol: 1, sourceDevelopment: true }
      return null
    })
    window.__TAURI_INTERNALS__ = { invoke }
    const wrapper = mountFirstRun()
    await flushPromises()
    expect(wrapper.find('[data-first-run="terminal"]').exists()).toBe(false)
    expect(shimsApi.status).not.toHaveBeenCalled()
    wrapper.unmount()
    delete window.__TAURI_INTERNALS__
  })

  it("hides the terminal command row when the server cannot manage shims", async () => {
    shell()
    shimsApi.status.mockRejectedValue(new Error("404"))
    const wrapper = mountFirstRun()
    await flushPromises()
    expect(wrapper.find('[data-first-run="terminal"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it("dismisses the card and its terminal switch with Done", async () => {
    shell()
    const wrapper = mountFirstRun()
    await flushPromises()
    expect(wrapper.find('[data-first-run="terminal"]').exists()).toBe(true)

    await wrapper.get('[data-first-run="done"]').trigger("click")
    await flushPromises()

    expect(wrapper.find('[data-first-run="terminal"]').exists()).toBe(false)
    expect(wrapper.find('[data-test="desktop-first-run"]').exists()).toBe(false)
    wrapper.unmount()
  })
})
