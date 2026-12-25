# Keeps the second Windows seat connected, in a window beyond every monitor. Windows first tries
# the password of the present sign-in. If that does not open the seat, it asks in its own dialog,
# centred on this window. Check: builds the window without showing it.
param(
    [Parameter(Mandatory)][string]$Said,
    [Parameter(Mandatory)][string]$Wish,
    [Parameter(Mandatory)][string]$Title,
    [Parameter(Mandatory)][string]$Asks,
    [switch]$Check
)
$ErrorActionPreference = "Stop"
# The compiler takes a folder in LIB that is gone for a fault.
$env:LIB = ""
Add-Type -ReferencedAssemblies System.Windows.Forms, System.Drawing -TypeDefinition @"
using System;
using System.Drawing;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Windows.Forms;

public static class Log {
    public static string Path;
    public static void Say(string what) { System.IO.File.AppendAllText(Path, what + "\n"); }
}

[ComImport, Guid("302D8188-0052-4807-806A-362B628F9AC5"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
public interface IExtendedSettings {
    [PreserveSig] int put_Property([MarshalAs(UnmanagedType.BStr)] string name, [In, MarshalAs(UnmanagedType.Struct)] ref object value);
    [PreserveSig] int get_Property([MarshalAs(UnmanagedType.BStr)] string name, [MarshalAs(UnmanagedType.Struct)] out object value);
}

[ComImport, Guid("336D5562-EFA8-482E-8CB3-C5C0FC7A7DB6"), InterfaceType(ComInterfaceType.InterfaceIsIDispatch)]
public interface IEventsOfControl {
    [DispId(2)] void OnConnected();
    [DispId(3)] void OnLoginComplete();
    [DispId(4)] void OnDisconnected(int reason);
    [DispId(10)] void OnFatalError(int code);
    [DispId(11)] void OnWarning(int code);
    [DispId(18)] void OnAuthenticationWarningDisplayed();
    [DispId(22)] void OnLogonError(int code);
}

[ClassInterface(ClassInterfaceType.None)]
public class Heard : IEventsOfControl {
    public object Ocx;
    public static SeatWindow Window;
    public void OnConnected() { }
    public void OnLoginComplete() { Window.SignedIn(); Log.Say("signed in"); }
    public void OnDisconnected(int reason) {
        if (Window.AsksNow()) return;
        object more = Ocx.GetType().InvokeMember("ExtendedDisconnectReason", BindingFlags.GetProperty, null, Ocx, null);
        string text = ""; try { text = (string)Ocx.GetType().InvokeMember("GetErrorDescription", BindingFlags.InvokeMethod, null, Ocx, new object[] { (uint)reason, Convert.ToUInt32(more) }); } catch (Exception e) { text = e.Message; }
        Log.Say("ended " + reason + " " + more + " " + text.Trim());
        Application.Exit();
    }
    public void OnFatalError(int code) { Log.Say("fatal " + code); Application.Exit(); }
    public void OnWarning(int code) { }
    public void OnAuthenticationWarningDisplayed() { }
    public void OnLogonError(int code) { }
}

[ComImport, Guid("56FDF342-FD6D-11D0-958A-006097C9A090"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
public interface ITaskbarList { void HrInit(); void AddTab(IntPtr w); void DeleteTab(IntPtr w); void ActivateTab(IntPtr w); void SetActiveAlt(IntPtr w); }
[ComImport, Guid("56FDF344-FD6D-11D0-958A-006097C9A090")]
public class TaskbarList { }

[ComImport, Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")]
public class DeviceList { }
[ComImport, Guid("A95664D2-9614-4F35-A746-DE8DB63617E6"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
public interface IDeviceList { void EnumAudioEndpoints(int flow, int state, out IDevices found); void GetDefaultAudioEndpoint(int flow, int role, out IDevice found); }
[ComImport, Guid("0BD7A1BE-7A1A-44DB-8397-CC5392387B5E"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
public interface IDevices { void GetCount(out int count); void Item(int index, out IDevice found); }
[ComImport, Guid("D666063F-1587-4E43-81F1-B948E807363F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
public interface IDevice { void Activate(ref Guid kind, int context, IntPtr more, [MarshalAs(UnmanagedType.IUnknown)] out object made); }
[ComImport, Guid("77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
public interface ISounds { void GetAudioSessionControl(IntPtr group, int flags, out IntPtr control); void GetSimpleAudioVolume(IntPtr group, int flags, out IVolume volume); void GetSessionEnumerator(out ISoundList list); }
[ComImport, Guid("E2F5BB11-0570-40CA-ACDD-3AA01277DEE8"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
public interface ISoundList { void GetCount(out int count); void GetSession(int index, out ISound found); }
[ComImport, Guid("BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
public interface ISound {
    void GetState(out int state); void GetDisplayName(out IntPtr name); void SetDisplayName(IntPtr name, IntPtr why);
    void GetIconPath(out IntPtr path); void SetIconPath(IntPtr path, IntPtr why); void GetGroupingParam(out Guid group);
    void SetGroupingParam(ref Guid group, IntPtr why); void RegisterNotification(IntPtr who); void UnregisterNotification(IntPtr who);
    void GetSessionIdentifier(out IntPtr id); void GetSessionInstanceIdentifier(out IntPtr id); [PreserveSig] int GetProcessId(out int process);
}
[ComImport, Guid("87CE5498-68D6-44E5-9215-6DA47EF883D8"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
public interface IVolume { void SetMasterVolume(float level, IntPtr why); void GetMasterVolume(out float level); void SetMute([MarshalAs(UnmanagedType.Bool)] bool muted, IntPtr why); void GetMute([MarshalAs(UnmanagedType.Bool)] out bool muted); }

// The sound of the seat comes out of this process, so its own entries in the volume mixer are the seat's.
public static class Sound {
    static ISounds Of(IDevice device) {
        Guid kind = typeof(ISounds).GUID; object made; device.Activate(ref kind, 1, IntPtr.Zero, out made); return (ISounds)made;
    }
    public static int Mute(bool muted) {
        int told = 0; IDeviceList all = (IDeviceList)new DeviceList(); IVolume volume;
        try { IDevice usual; all.GetDefaultAudioEndpoint(0, 0, out usual); Of(usual).GetSimpleAudioVolume(IntPtr.Zero, 0, out volume); volume.SetMute(muted, IntPtr.Zero); told++; }
        catch (COMException) { return 0; }
        int own = System.Diagnostics.Process.GetCurrentProcess().Id, devices; IDevices list; all.EnumAudioEndpoints(0, 1, out list); list.GetCount(out devices);
        for (int d = 0; d < devices; d++) {
            IDevice device; list.Item(d, out device); ISoundList sounds; int count;
            try { Of(device).GetSessionEnumerator(out sounds); sounds.GetCount(out count); } catch (COMException) { continue; }
            for (int s = 0; s < count; s++) {
                ISound sound; int process; sounds.GetSession(s, out sound); sound.GetProcessId(out process);
                if (process == own) { ((IVolume)sound).SetMute(muted, IntPtr.Zero); told++; }
            }
        }
        return told;
    }
}

public class RdpControl : AxHost {
    AxHost.ConnectionPointCookie cookie;
    protected override void CreateSink() { try { Heard h = new Heard(); h.Ocx = GetOcx(); cookie = new AxHost.ConnectionPointCookie(GetOcx(), h, typeof(IEventsOfControl)); } catch (Exception e) { Log.Say("no events: " + e.Message); } }
    public RdpControl(string clsid) : base(clsid) { }
    public object Ocx { get { return GetOcx(); } }
}

// Two switches of Windows' control that are not open to scripts, by their place in IMsRdpClientNonScriptable5.
public static class Question {
    const int BeforeConnecting = 19, IfRefused = 63;
    delegate int Put(IntPtr control, short on);
    static void Switch(object ocx, int place, bool on) {
        Guid kind = new Guid("4F6996D5-D7B1-412C-B0FF-063718566907"); IntPtr any = Marshal.GetIUnknownForObject(ocx), control;
        int hr = Marshal.QueryInterface(any, ref kind, out control); Marshal.Release(any); Marshal.ThrowExceptionForHR(hr);
        try {
            IntPtr code = Marshal.ReadIntPtr(Marshal.ReadIntPtr(control), place * IntPtr.Size);
            Marshal.ThrowExceptionForHR(((Put)Marshal.GetDelegateForFunctionPointer(code, typeof(Put)))(control, (short)(on ? -1 : 0)));
        } finally { Marshal.Release(control); }
    }
    public static void Allow(object ocx, bool on) { Switch(ocx, BeforeConnecting, on); Switch(ocx, IfRefused, on); }
}

// Windows leaves the keyboard with the program that has it; a thread that shares its input may pass it on.
public static class Front {
    delegate bool Each(IntPtr w, IntPtr more);
    [DllImport("user32.dll")] static extern bool EnumWindows(Each each, IntPtr more);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr w);
    [DllImport("user32.dll")] static extern bool IsHungAppWindow(IntPtr w);
    [DllImport("user32.dll")] static extern IntPtr GetAncestor(IntPtr w, uint which);
    [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr w);
    [DllImport("user32.dll")] static extern bool AttachThreadInput(uint one, uint other, bool on);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr w, IntPtr process);
    [DllImport("kernel32.dll")] static extern uint GetCurrentThreadId();
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    // The visible window that belongs to another one, or none.
    public static IntPtr DialogOf(IntPtr owner) {
        IntPtr found = IntPtr.Zero;
        EnumWindows(delegate(IntPtr w, IntPtr more) { if (w != owner && IsWindowVisible(w) && GetAncestor(w, 3) == owner) found = w; return found == IntPtr.Zero; }, IntPtr.Zero);
        return found;
    }
    public static bool Give(IntPtr w) {
        IntPtr front = GetForegroundWindow(); if (front == w) return true;
        uint own = GetCurrentThreadId(), other = GetWindowThreadProcessId(front, IntPtr.Zero);
        bool shared = other != 0 && other != own && !IsHungAppWindow(front) && AttachThreadInput(own, other, true);
        SetForegroundWindow(w);
        if (shared) AttachThreadInput(own, other, false);
        return GetForegroundWindow() == w;
    }
}

public class SeatWindow : Form {
    // So many looks Windows gets to let the question have the keyboard.
    const int GivenIn = 6;
    // A seat that is connected but not signed in after this long stays at its lock screen.
    const int LockedMs = 20000;
    readonly RdpControl rdp;
    protected override bool ShowWithoutActivation { get { return true; } }
    protected override CreateParams CreateParams { get { CreateParams p = base.CreateParams; p.ExStyle |= 0x08000000 | 0x40000; return p; } }
    readonly Timer timer = new Timer();
    int before = -1;

    static object Get(object o, string name) { return o.GetType().InvokeMember(name, BindingFlags.GetProperty, null, o, null); }
    static void Set(object o, string name, object value) { o.GetType().InvokeMember(name, BindingFlags.SetProperty, null, o, new object[] { value }); }

    public SeatWindow(string clsid, string user, string title, string question, string wish) {
        Text = title; this.wish = wish; this.user = user;
        FormBorderStyle = FormBorderStyle.None; ShowInTaskbar = false; StartPosition = FormStartPosition.Manual;
        using (Graphics g = Graphics.FromHwnd(IntPtr.Zero)) scale = g.DpiX / 96f;
        BackColor = Color.FromArgb(34, 31, 29);
        asks = new Label(); asks.Dock = DockStyle.Top; asks.Height = (int)(64 * scale); asks.TextAlign = ContentAlignment.MiddleCenter;
        asks.ForeColor = Color.FromArgb(243, 239, 233); asks.Font = new Font("Microsoft JhengHei UI", 12f);
        asks.Text = question;
        rdp = new RdpControl(clsid);
        ((System.ComponentModel.ISupportInitialize)rdp).BeginInit();
        rdp.Dock = DockStyle.Fill;
        Controls.Add(rdp);
        ((System.ComponentModel.ISupportInitialize)rdp).EndInit();
        Heard.Window = this;
        CreateControl();
        rdp.CreateControl();
        object ocx = rdp.Ocx;
        Set(ocx, "Server", "localhost");
        Set(ocx, "UserName", user);
        Set(ocx, "DesktopWidth", 1920);
        Set(ocx, "DesktopHeight", 1080);
        Set(ocx, "ColorDepth", 32);
        object more = Get(ocx, "AdvancedSettings9");
        Set(more, "SmartSizing", false);
        Set(more, "GrabFocusOnConnect", false);
        Set(more, "EnableCredSspSupport", true);
        Set(more, "AudioRedirectionMode", 0);
        Set(more, "RedirectClipboard", false);
        object yes = true;
        int hr = ((IExtendedSettings)ocx).put_Property("ConnectToChildSession", ref yes);
        if (hr != 0) throw new COMException("ConnectToChildSession", hr);
        timer.Interval = 500;
        timer.Tick += delegate { Look(); };
    }

    void Call(string what) { rdp.Ocx.GetType().InvokeMember(what, BindingFlags.InvokeMethod, null, rdp.Ocx, null); }
    public void Start() { Question.Allow(rdp.Ocx, false); Call("Connect"); timer.Start(); }

    bool asked, signedIn, given;
    int connectedAt, tries;
    IntPtr users;
    // The user pressed the button that leads to the question, so the keyboard goes to it, once.
    void GiveKeyboard() {
        IntPtr question = Front.DialogOf(Handle);
        if (question == IntPtr.Zero) return;
        given = Front.Give(question) || ++tries == GivenIn;
        // A window that is refused the front can also lose its place above the others.
        OnTop(Handle); OnTop(question);
        if (given) Log.Say(tries == GivenIn ? "without the keyboard" : "with the keyboard");
    }
    static void OnTop(IntPtr w) { SetWindowPos(w, (IntPtr)(-1), 0, 0, 0, 0, 0x1 | 0x2 | 0x10); }
    public void SignedIn() { signedIn = true; }
    // After a connection ended: whether the user is asked for the password now, which happens once.
    // The control has forgotten the name when Windows refused its first try.
    public bool AsksNow() {
        if (asked || signedIn) return false;
        asked = true; Log.Say("asks");
        BeginInvoke((MethodInvoker)delegate { ToFront(); Set(rdp.Ocx, "UserName", user); Question.Allow(rdp.Ocx, true); Call("Connect"); });
        return true;
    }

    [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr w, IntPtr after, int x, int y, int cx, int cy, uint how);
    readonly string wish, user;
    bool muted;
    readonly float scale;
    readonly Label asks;
    [DllImport("user32.dll")] static extern int GetWindowLong(IntPtr w, int what);
    [DllImport("user32.dll")] static extern int SetWindowLong(IntPtr w, int what, int value);
    // The entry in the taskbar is only for the question; the window stays shown, as a hidden one gets no pictures.
    void InTaskbar(bool on) {
        int style = GetWindowLong(Handle, -20);
        SetWindowLong(Handle, -20, on ? (style & ~0x08000080) | 0x40000 : (style & ~0x40000) | 0x08000080);
        ITaskbarList list = (ITaskbarList)new TaskbarList(); list.HrInit(); if (on) list.AddTab(Handle); else list.DeleteTab(Handle);
    }
    // Windows centres its question on this window, so it stands on the pointer's screen for it.
    public void ToFront() {
        Rectangle area = Screen.FromPoint(Cursor.Position).WorkingArea;
        Controls.Add(asks); ClientSize = new Size((int)(560 * scale), (int)(620 * scale));
        Location = new Point(area.X + (area.Width - Width) / 2, area.Y + (area.Height - Height) / 2);
        TopMost = true; InTaskbar(true);
        if (Visible) { users = Front.GetForegroundWindow(); Front.Give(Handle); }
    }
    // Out of sight, in the size of the seat; its programs draw on.
    public void Away() {
        if (Front.GetForegroundWindow() == Handle) Front.Give(users);
        TopMost = false; Controls.Remove(asks); InTaskbar(false);
        ClientSize = new Size(1920, 1080); SetWindowPos(Handle, (IntPtr)1, 20000, 0, 0, 0, 0x1 | 0x10);
    }
    // While the sound is off, a sound that starts anew is switched off too.
    void Follow() {
        bool wanted = false; try { wanted = System.IO.File.ReadAllText(wish).Trim() == "muted"; } catch (System.IO.IOException) { return; }
        if (wanted || muted) Sound.Mute(wanted);
        muted = wanted;
    }
    // Windows remembers a muted program; the next PowerShell shall be heard.
    protected override void OnFormClosed(FormClosedEventArgs e) { Unmute(); base.OnFormClosed(e); }
    public void Unmute() { if (muted) Sound.Mute(false); muted = false; }

    void Look() {
        int now = Convert.ToInt32(Get(rdp.Ocx, "Connected"));
        Follow();
        if (asked && !given && now != 1) GiveKeyboard();
        if (now == 1 && before == 1 && !signedIn && Environment.TickCount - connectedAt > LockedMs) {
            connectedAt = Environment.TickCount;
            if (asked) Log.Say("locked");
            Call("Disconnect"); return;
        }
        if (now == before) return;
        before = now;
        if (now != 1) return;
        connectedAt = Environment.TickCount; Away(); Log.Say("connected");
    }
}
"@

Add-Type -Namespace KT -Name Dpi -MemberDefinition '[DllImport("user32.dll")] public static extern bool SetProcessDPIAware();'
[void][KT.Dpi]::SetProcessDPIAware()
[Log]::Path = $Said
$window = New-Object SeatWindow '8B918B82-7985-4C24-89DF-C33AD2BBFBCD', "$env:USERDOMAIN\$env:USERNAME", $Title, $Asks, $Wish
$window.Away()
if ($Check) { "$([Sound]::Mute($true)) $([Sound]::Mute($false)) $($window.Bounds)"; $window.ToFront(); "$($window.Bounds)"; exit }
$window.add_Shown({ $window.Start() })
[System.Windows.Forms.Application]::Run($window)
$window.Unmute()
