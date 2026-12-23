import { readFileSync } from "node:fs"

import { afterEach, describe, expect, it, vi } from "vitest"
import { flushPromises } from "@vue/test-utils"

import {
  DESKTOP_PROTOCOL,
  ackOverlayWindow,
  ackPopoutWindow,
  checkShellUpdate,
  clipboardFilePaths,
  openPopoutWindow,
  popoutWindowsSupported,
  closeOverlayWindow,
  getCloseToTray,
  exportDiagnostics,
  getBackendStatus,
  getShellSettings,
  nativeDialogsSupported,
  openLogs,
  repairRuntime,
  restartBackend,
  patchShellSettings,
  pickFilesNative,
  pickFolderNative,
  saveFileNative,
  getSummonShortcut,
  openOverlayWindow,
  setSummonShortcut,
  setAttentionState,
  setTraySessions,
  setCloseToTray,
  overlayWindowsSupported,
  setOverlayBounds,
  setOverlayHitRegions,
  startOverlayDrag,
  installShellUpdate,
  desktopCapabilities,
  getAutostart,
  hasDesktopHost,
  hostKind,
  hostSupports,
  onHostReady,
  openExternalViaHost,
  requestDesktopAttention,
  setAutostart,
  showDesktopNotification,
  takeDeepLink,
} from "@/platform/desktop/hostBridge"

afterEach(() => {
  delete window.pywebview
  delete window.__TAURI_INTERNALS__
})

it("preserves unavailable autostart for development shells", async () => {
  window.__TAURI_INTERNALS__ = { invoke: vi.fn(async () => null) }
  expect(await getAutostart()).toBe(null)
})

describe("hostBridge", () => {
  it("allows clipboard paths in main and popped-out session windows", () => {
    for (const window of ["main", "popout"]) {
      const capability = JSON.parse(
        readFileSync(`../../packaging/desktop/src-tauri/capabilities/${window}.json`, "utf8"),
      )
      expect(capability.permissions).toContain("allow-clipboard-file-paths")
    }
  })

  it("reads clipboard file paths through the host and safely falls back", async () => {
    expect(await clipboardFilePaths()).toEqual([])
    window.pywebview = { api: {} }
    expect(await clipboardFilePaths()).toEqual([])
    delete window.pywebview
    const invoke = vi.fn().mockResolvedValue(["C:\\notes.txt", "C:\\other.txt"])
    window.__TAURI_INTERNALS__ = { invoke }
    expect(await clipboardFilePaths()).toEqual(["C:\\notes.txt", "C:\\other.txt"])
    expect(invoke).toHaveBeenCalledWith("clipboard_file_paths", {})
    invoke.mockResolvedValue(null)
    expect(await clipboardFilePaths()).toEqual([])
    invoke.mockRejectedValue(new Error("unsupported"))
    expect(await clipboardFilePaths()).toEqual([])
  })

  it("rechecks capabilities when pywebview fills its existing API object on ready", async () => {
    const api = {}
    window.pywebview = { api }
    const seen = []
    const off = onHostReady(async () => seen.push(await desktopCapabilities()))
    try {
      await flushPromises()
      expect(seen).toEqual([null])
      api.get_desktop_capabilities = vi.fn(async () => ({
        surface: "desktop",
        protocol: 1,
        nativeAttention: true,
      }))
      window.dispatchEvent(new Event("pywebviewready"))
      await flushPromises()
      expect(seen.at(-1)?.nativeAttention).toBe(true)
      expect((await desktopCapabilities()).nativeAttention).toBe(true)
      expect(api.get_desktop_capabilities).toHaveBeenCalledTimes(1)
    } finally {
      off()
    }
  })

  it("retries failed capability queries and coalesces concurrent requests", async () => {
    const invoke = vi
      .fn()
      .mockRejectedValueOnce(new Error("not ready"))
      .mockResolvedValue({ surface: "desktop", protocol: 1, overlayWindows: true })
    window.__TAURI_INTERNALS__ = { invoke }
    expect(await desktopCapabilities()).toBeNull()
    const values = await Promise.all([desktopCapabilities(), desktopCapabilities()])
    expect(values[0]?.overlayWindows).toBe(true)
    expect(values[1]).toEqual(values[0])
    expect(invoke).toHaveBeenCalledTimes(2)
  })
  it("reports no host in a plain browser and degrades every operation", async () => {
    expect(hostKind()).toBeNull()
    expect(hasDesktopHost()).toBe(false)
    expect(hostSupports("open_external")).toBe(false)
    expect(await desktopCapabilities()).toBeNull()
    expect(await requestDesktopAttention()).toBe(false)
    expect(await openExternalViaHost("https://example.test")).toBe(false)
  })

  it("routes calls to pywebview with positional arguments", async () => {
    const api = {
      get_desktop_capabilities: vi.fn(async () => ({
        surface: "desktop",
        protocol: DESKTOP_PROTOCOL,
        nativeAttention: true,
      })),
      request_desktop_attention: vi.fn(async () => true),
      open_external: vi.fn(async () => true),
    }
    window.pywebview = { api }

    expect(hostKind()).toBe("pywebview")
    expect((await desktopCapabilities()).nativeAttention).toBe(true)
    expect(await requestDesktopAttention()).toBe(true)
    expect(await openExternalViaHost("https://example.test/a")).toBe(true)
    expect(api.open_external).toHaveBeenCalledWith("https://example.test/a")
  })

  it("routes calls to Tauri through invoke with named arguments", async () => {
    const invoke = vi.fn(async (name) => (name === "open_external" ? true : null))
    window.__TAURI_INTERNALS__ = { invoke }

    expect(hostKind()).toBe("tauri")
    expect(await openExternalViaHost("https://example.test/b")).toBe(true)
    expect(invoke).toHaveBeenCalledWith("open_external", { args: ["https://example.test/b"] })
  })

  it("ignores capabilities from another protocol version or surface", async () => {
    window.pywebview = {
      api: { get_desktop_capabilities: async () => ({ surface: "desktop", protocol: 99 }) },
    }
    expect(await desktopCapabilities()).toBeNull()
    window.pywebview = {
      api: { get_desktop_capabilities: async () => ({ surface: "web", protocol: 1 }) },
    }
    expect(await desktopCapabilities()).toBeNull()
  })

  it("treats a failing shell call as unavailable", async () => {
    window.pywebview = {
      api: {
        get_desktop_capabilities: async () => {
          throw new Error("boom")
        },
        request_desktop_attention: async () => {
          throw new Error("boom")
        },
        open_external: async () => {
          throw new Error("boom")
        },
      },
    }
    expect(await desktopCapabilities()).toBeNull()
    expect(await requestDesktopAttention()).toBe(false)
    expect(await openExternalViaHost("https://example.test")).toBe(false)
  })

  it("only counts an exact true as success", async () => {
    window.pywebview = { api: { open_external: async () => "yes" } }
    expect(await openExternalViaHost("https://example.test")).toBe(false)
  })

  it("does not call a method the shell lacks", async () => {
    window.pywebview = { api: {} }
    expect(hostSupports("open_external")).toBe(false)
    expect(await openExternalViaHost("https://example.test")).toBe(false)
  })

  it("shows notifications and reads or changes autostart through the shell", async () => {
    const api = {
      show_notification: vi.fn(async () => true),
      get_autostart: vi.fn(async () => true),
      set_autostart: vi.fn(async () => true),
      take_deep_link: vi.fn(async () => "kt://session/x"),
    }
    window.pywebview = { api }

    expect(await showDesktopNotification("Title", "Body")).toBe(true)
    expect(api.show_notification).toHaveBeenCalledWith("Title", "Body")
    expect(await getAutostart()).toBe(true)
    expect(await setAutostart(false)).toBe(false)
    expect(api.set_autostart).toHaveBeenCalledWith(false)
    expect(await takeDeepLink()).toBe("kt://session/x")
  })

  it("checks for and installs a shell update through the shell", async () => {
    const api = {
      check_shell_update: vi.fn(async () => ({ available: true, version: "9.9.9" })),
      install_shell_update: vi.fn(async () => true),
    }
    window.pywebview = { api }

    expect(await checkShellUpdate()).toEqual({ available: true, version: "9.9.9" })
    expect(await installShellUpdate()).toBe(true)
  })

  it("treats a shell without updates or a failing update as nothing to do", async () => {
    window.pywebview = { api: {} }
    expect(await checkShellUpdate()).toBeNull()
    expect(await installShellUpdate()).toBe(false)
    window.pywebview = {
      api: {
        check_shell_update: async () => {
          throw new Error("offline")
        },
        install_shell_update: async () => {
          throw new Error("offline")
        },
      },
    }
    expect(await checkShellUpdate()).toBeNull()
    expect(await installShellUpdate()).toBe(false)
  })

  it("reports the state the shell actually reached when it refuses a change", async () => {
    window.pywebview = { api: { set_autostart: vi.fn(async () => false) } }

    expect(await setAutostart(true)).toBe(false)
  })

  it("answers null or false for the optional operations of a shell without them", async () => {
    window.pywebview = { api: {} }

    expect(await showDesktopNotification("a", "b")).toBe(false)
    expect(await getAutostart()).toBeNull()
    expect(await setAutostart(true)).toBeNull()
    expect(await takeDeepLink()).toBeNull()
  })

  it("reads and changes close-to-tray and sends attention counts", async () => {
    const api = {
      get_close_to_tray: vi.fn(async () => true),
      set_close_to_tray: vi.fn(async () => true),
      set_attention_state: vi.fn(async () => true),
      set_tray_sessions: vi.fn(async () => true),
    }
    window.pywebview = { api }
    expect(await getCloseToTray()).toBe(true)
    expect(await setCloseToTray(false)).toBe(false)
    expect(api.set_close_to_tray).toHaveBeenCalledWith(false)
    expect(await setAttentionState({ waiting: 2.9, failed: -4, running: 1 })).toBe(true)
    expect(api.set_attention_state).toHaveBeenCalledWith({
      waiting: 2,
      failed: 0,
      running: 1,
      finished: 0,
    })
    expect(await setTraySessions({ waiting: [{ id: 7, label: "A" }] })).toBe(true)
    expect(api.set_tray_sessions).toHaveBeenCalledWith({
      waiting: [{ id: "7", label: "A" }],
      sessions: [],
    })
    expect(
      await setTraySessions({
        waiting: [],
        sessions: [{ id: "s1", label: "S1" }],
        labels: { show: "显示 KohakuTerrarium", backendRunning: "后端：运行中 - {mb} MB" },
      }),
    ).toBe(true)
    expect(api.set_tray_sessions).toHaveBeenLastCalledWith({
      waiting: [],
      sessions: [{ id: "s1", label: "S1" }],
      labels: { show: "显示 KohakuTerrarium", backendRunning: "后端：运行中 - {mb} MB" },
    })

    api.set_close_to_tray.mockResolvedValue(false)
    expect(await setCloseToTray(true)).toBe(false)
    window.pywebview = { api: {} }
    expect(await getCloseToTray()).toBeNull()
    expect(await setCloseToTray(true)).toBeNull()
    expect(await setAttentionState({ waiting: 1 })).toBe(false)
    expect(await setTraySessions()).toBe(false)
  })

  it("opens session windows through Tauri only", async () => {
    expect(popoutWindowsSupported()).toBe(false)
    expect(await openPopoutWindow({ label: "popout-a", scope: "s" })).toBe(false)
    const invoke = vi.fn(async () => true)
    window.__TAURI_INTERNALS__ = { invoke }
    expect(popoutWindowsSupported()).toBe(true)
    expect(await openPopoutWindow({ label: "popout-a", scope: "s" })).toBe(true)
    expect(invoke).toHaveBeenLastCalledWith("open_popout_window", {
      args: [{ label: "popout-a", scope: "s" }],
    })
    expect(await ackPopoutWindow()).toBe(true)
    expect(invoke).toHaveBeenLastCalledWith("popout_ack", {})
    delete window.__TAURI_INTERNALS__
    window.pywebview = { api: { open_popout_window: async () => true } }
    expect(popoutWindowsSupported()).toBe(false)
  })

  it("reads, sets and clears the summon shortcut", async () => {
    const api = {
      get_summon_shortcut: vi.fn(async () => ({ shortcut: "Alt+K" })),
      set_summon_shortcut: vi.fn(async () => true),
    }
    window.pywebview = { api }
    expect(await getSummonShortcut()).toBe("Alt+K")
    expect(await setSummonShortcut("Alt+J")).toBe(true)
    expect(api.set_summon_shortcut).toHaveBeenLastCalledWith("Alt+J")
    expect(await setSummonShortcut(null)).toBe(true)
    expect(api.set_summon_shortcut).toHaveBeenLastCalledWith(null)
    api.get_summon_shortcut.mockResolvedValue({ shortcut: null })
    expect(await getSummonShortcut()).toBeNull()
    window.pywebview = { api: {} }
    expect(await getSummonShortcut()).toBeNull()
    expect(await setSummonShortcut("Alt+J")).toBe(false)
  })

  it("drives native overlay windows through Tauri only", async () => {
    const invoke = vi.fn(async (command) =>
      command === "get_desktop_capabilities"
        ? {
            surface: "desktop",
            protocol: 1,
            overlayWindows: true,
            overlayResize: true,
            overlayPlacementNative: true,
          }
        : true,
    )
    window.__TAURI_INTERNALS__ = { invoke }
    await desktopCapabilities()
    expect(overlayWindowsSupported()).toBe(true)
    const spec = { label: "overlay-a", key: "ext:p/o", width: 100, height: 80 }
    expect(await openOverlayWindow(spec)).toBe(true)
    expect(invoke).toHaveBeenLastCalledWith("open_overlay_window", { args: [spec] })
    expect(await closeOverlayWindow("overlay-a")).toBe(true)
    expect(invoke).toHaveBeenLastCalledWith("close_overlay_window", { args: ["overlay-a"] })
    expect(await setOverlayBounds(1, 2, 3, 4)).toBe(true)
    expect(invoke).toHaveBeenLastCalledWith("overlay_set_bounds", { args: [1, 2, 3, 4] })
    expect(await setOverlayHitRegions([[0, 0, 5, 5]])).toBe(true)
    expect(invoke).toHaveBeenLastCalledWith("overlay_set_hit_regions", { args: [[[0, 0, 5, 5]]] })
    expect(await startOverlayDrag()).toBe(true)
    expect(invoke).toHaveBeenLastCalledWith("overlay_start_drag", {})
    expect(await ackOverlayWindow()).toBe(true)

    delete window.__TAURI_INTERNALS__
    window.pywebview = { api: { open_overlay_window: async () => true } }
    expect(overlayWindowsSupported()).toBe(false)
    window.__TAURI_INTERNALS__ = {
      invoke: async () => {
        throw new Error("denied")
      },
    }
    delete window.pywebview
    expect(await openOverlayWindow(spec)).toBe(false)
    delete window.__TAURI_INTERNALS__
    expect(await openOverlayWindow(spec)).toBe(false)
  })

  it("shows native dialogs through Tauri only and tells cancel from unsupported", async () => {
    expect(nativeDialogsSupported()).toBe(false)
    expect(await pickFolderNative({ title: "x" })).toBeUndefined()
    expect(await pickFilesNative()).toBeUndefined()
    expect(await saveFileNative()).toBeUndefined()
    window.pywebview = { api: { pick_folder: async () => "/p" } }
    expect(nativeDialogsSupported()).toBe(false)
    delete window.pywebview

    const answers = { pick_folder: "C:\\a", pick_files: ["C:\\b", "C:\\c"], save_file: null }
    const invoke = vi.fn(async (name) => answers[name])
    window.__TAURI_INTERNALS__ = { invoke }
    expect(nativeDialogsSupported()).toBe(true)
    expect(await pickFolderNative({ title: "Pick" })).toBe("C:\\a")
    expect(invoke).toHaveBeenLastCalledWith("pick_folder", { args: [{ title: "Pick" }] })
    expect(await pickFilesNative({ filters: [] })).toEqual(["C:\\b", "C:\\c"])
    expect(await saveFileNative({ fileName: "x.json" })).toBeNull()
    answers.pick_folder = null
    answers.pick_files = null
    expect(await pickFolderNative()).toBeNull()
    expect(await pickFilesNative()).toEqual([])

    window.__TAURI_INTERNALS__ = {
      invoke: async () => {
        throw new Error("denied")
      },
    }
    expect(await pickFolderNative()).toBeUndefined()
    expect(await pickFilesNative()).toBeUndefined()
    expect(await saveFileNative()).toBeUndefined()
  })

  it("controls the backend, repairs the runtime and exports diagnostics through Tauri only", async () => {
    expect(await getBackendStatus()).toBeNull()
    expect(await restartBackend()).toBe(false)
    expect(await openLogs()).toBe(false)
    expect(await repairRuntime()).toBe(false)
    expect(await exportDiagnostics()).toEqual({ ok: false, error: "unsupported" })

    const answers = {
      get_backend_status: { state: "running", port: 8001 },
      export_diagnostics: { ok: true, path: "C:/out.zip", files: 6 },
    }
    const invoke = vi.fn(async (name) => (name in answers ? answers[name] : true))
    window.__TAURI_INTERNALS__ = { invoke }
    expect(await getBackendStatus()).toEqual({ state: "running", port: 8001 })
    expect(await restartBackend()).toBe(true)
    expect(invoke).toHaveBeenLastCalledWith("restart_backend", {})
    expect(await repairRuntime()).toBe(true)
    expect(invoke).toHaveBeenLastCalledWith("repair_runtime", {})
    expect(await exportDiagnostics()).toMatchObject({ ok: true, files: 6 })
    expect(invoke).toHaveBeenLastCalledWith("export_diagnostics", {})
    await exportDiagnostics("C:/chosen.zip")
    expect(invoke).toHaveBeenLastCalledWith("export_diagnostics", { args: ["C:/chosen.zip"] })

    window.__TAURI_INTERNALS__ = {
      invoke: async () => {
        throw new Error("denied")
      },
    }
    expect(await getBackendStatus()).toBeNull()
    expect(await restartBackend()).toBe(false)
    expect(await exportDiagnostics()).toEqual({ ok: false, error: "denied" })
  })

  it("reads and patches shell settings through Tauri only", async () => {
    expect(await getShellSettings()).toBeNull()
    expect(await patchShellSettings({ keepAwake: "never" })).toBeNull()
    window.pywebview = { api: { get_shell_settings: async () => ({ keepAwake: "never" }) } }
    expect(await getShellSettings()).toBeNull()
    delete window.pywebview

    const invoke = vi.fn(async (name, payload) => {
      if (name === "get_shell_settings") return { keepAwake: "running" }
      return payload.args[0].keepAwake === "bad"
        ? { ok: false, error: "invalid keepAwake" }
        : { ok: true, settings: { keepAwake: payload.args[0].keepAwake } }
    })
    window.__TAURI_INTERNALS__ = { invoke }
    expect(await getShellSettings()).toEqual({ keepAwake: "running" })
    expect(await patchShellSettings({ keepAwake: "never" })).toEqual({ keepAwake: "never" })
    expect(invoke).toHaveBeenLastCalledWith("patch_shell_settings", {
      args: [{ keepAwake: "never" }],
    })
    expect(await patchShellSettings({ keepAwake: "bad" })).toBeNull()
    window.__TAURI_INTERNALS__ = {
      invoke: async () => {
        throw new Error("denied")
      },
    }
    expect(await getShellSettings()).toBeNull()
    expect(await patchShellSettings({ keepAwake: "never" })).toBeNull()
  })

  it("onHostReady fires immediately when hosted and again on pywebviewready", () => {
    const listener = vi.fn()
    window.pywebview = { api: {} }
    const stop = onHostReady(listener)
    expect(listener).toHaveBeenCalledTimes(1)
    window.dispatchEvent(new Event("pywebviewready"))
    expect(listener).toHaveBeenCalledTimes(2)
    stop()
    window.dispatchEvent(new Event("pywebviewready"))
    expect(listener).toHaveBeenCalledTimes(2)
  })

  it("onHostReady waits when no host is present yet", () => {
    const listener = vi.fn()
    const stop = onHostReady(listener)
    expect(listener).not.toHaveBeenCalled()
    window.pywebview = { api: {} }
    window.dispatchEvent(new Event("pywebviewready"))
    expect(listener).toHaveBeenCalledTimes(1)
    stop()
  })
})
