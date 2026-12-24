# Keeps the second Windows seat connected. Windows asks for the password in its own dialog,
# centred on this window; after that the window lies beyond every monitor. Check: builds the
# window without showing it.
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
    public void OnConnected() { }
    public void OnLoginComplete() { Log.Say("signed in"); }
    public void OnDisconnected(int reason) {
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

public class SeatWindow : Form {
    readonly RdpControl rdp;
    protected override bool ShowWithoutActivation { get { return true; } }
    protected override CreateParams CreateParams { get { CreateParams p = base.CreateParams; p.ExStyle |= 0x08000000 | 0x40000; return p; } }
    readonly Timer timer = new Timer();
    int before = -1;

    static object Get(object o, string name) { return o.GetType().InvokeMember(name, BindingFlags.GetProperty, null, o, null); }
    static void Set(object o, string name, object value) { o.GetType().InvokeMember(name, BindingFlags.SetProperty, null, o, new object[] { value }); }

    public SeatWindow(string clsid, string user, string title, string question, string wish) {
        Text = title; this.wish = wish;
        FormBorderStyle = FormBorderStyle.None; ShowInTaskbar = false; StartPosition = FormStartPosition.Manual;
        // Windows centres its question on this window, so it stands on the pointer's screen until the seat is connected.
        Rectangle area = Screen.FromPoint(Cursor.Position).WorkingArea;
        float scale; using (Graphics g = Graphics.FromHwnd(IntPtr.Zero)) scale = g.DpiX / 96f;
        ClientSize = new Size((int)(560 * scale), (int)(620 * scale));
        Location = new Point(area.X + (area.Width - Width) / 2, area.Y + (area.Height - Height) / 2);
        TopMost = true; BackColor = Color.FromArgb(34, 31, 29);
        asks = new Label(); asks.Dock = DockStyle.Top; asks.Height = (int)(64 * scale); asks.TextAlign = ContentAlignment.MiddleCenter;
        asks.ForeColor = Color.FromArgb(243, 239, 233); asks.Font = new Font("Microsoft JhengHei UI", 12f);
        asks.Text = question;
        rdp = new RdpControl(clsid);
        ((System.ComponentModel.ISupportInitialize)rdp).BeginInit();
        rdp.Dock = DockStyle.Fill;
        Controls.Add(rdp); Controls.Add(asks);
        ((System.ComponentModel.ISupportInitialize)rdp).EndInit();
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

    public void Start() {
        rdp.Ocx.GetType().InvokeMember("Connect", BindingFlags.InvokeMethod, null, rdp.Ocx, null);
        timer.Start();
    }

    [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr w, IntPtr after, int x, int y, int cx, int cy, uint how);
    readonly string wish;
    bool muted;
    bool away;
    readonly Label asks;
    [DllImport("user32.dll")] static extern int GetWindowLong(IntPtr w, int what);
    [DllImport("user32.dll")] static extern int SetWindowLong(IntPtr w, int what, int value);
    // The entry in the taskbar is only for the question; the window stays shown, as a hidden one gets no pictures.
    void LeaveTaskbar() {
        SetWindowLong(Handle, -20, (GetWindowLong(Handle, -20) & ~0x40000) | 0x80);
        ITaskbarList list = (ITaskbarList)new TaskbarList(); list.HrInit(); list.DeleteTab(Handle);
    }
    // Out of sight, in the size of the seat; its programs draw on.
    public void Away() {
        away = true; TopMost = false; Controls.Remove(asks); LeaveTaskbar();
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
        if (now == 1 && !away) Away();
        Follow();
        if (now == before) return;
        before = now;
        if (now == 1) Log.Say("connected");
    }
}
"@

Add-Type -Namespace KT -Name Dpi -MemberDefinition '[DllImport("user32.dll")] public static extern bool SetProcessDPIAware();'
[void][KT.Dpi]::SetProcessDPIAware()
[Log]::Path = $Said
$window = New-Object SeatWindow '8B918B82-7985-4C24-89DF-C33AD2BBFBCD', "$env:USERDOMAIN\$env:USERNAME", $Title, $Asks, $Wish
if ($Check) { "$([Sound]::Mute($true)) $([Sound]::Mute($false)) $($window.Bounds)"; $window.Away(); "$($window.Bounds)"; exit }
$window.add_Shown({ $window.Start() })
[System.Windows.Forms.Application]::Run($window)
$window.Unmute()
