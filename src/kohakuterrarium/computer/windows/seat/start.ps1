# Lets the Explorer of a session start a program there, as if the user had done it.
param([Parameter(Mandatory)][string]$Request)
$ErrorActionPreference = "Stop"
# The compiler takes a folder in LIB that is gone for a fault.
$env:LIB = ""
Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public static class Session {
    [StructLayout(LayoutKind.Sequential)]
    struct Options {
        public int size, flags, mode, deadline, track, context, locale;
        public IntPtr server, window;
    }
    [DllImport("ole32.dll", CharSet = CharSet.Unicode, PreserveSig = false)]
    static extern void CoGetObject(string name, ref Options options, ref Guid kind,
        [MarshalAs(UnmanagedType.IUnknown)] out object found);
    public static object Windows(int session) {
        Options options = new Options();
        options.size = Marshal.SizeOf(options);
        options.context = 4;
        Guid kind = new Guid("00000000-0000-0000-C000-000000000046");
        object found;
        CoGetObject("Session:" + session + "!new:9BA05972-F6A8-11CF-A442-00A0C90A8F39",
            ref options, ref kind, out found);
        return found;
    }
}
"@
$asked = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($Request)) | ConvertFrom-Json
$handle = 0
$desktop = [Session]::Windows($asked.session).FindWindowSW(
    [ref][object]0, [ref][object][Type]::Missing, 8, [ref]$handle, 1)
if ($null -eq $desktop) { throw "no desktop in session $($asked.session) yet" }
$desktop.Document.Application.ShellExecute(
    $asked.file, $asked.arguments, $asked.folder, "open", 0)
