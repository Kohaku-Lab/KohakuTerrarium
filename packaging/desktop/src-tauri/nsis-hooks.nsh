!include "FileFunc.nsh"
!include "TextFunc.nsh"
!define KT_HOOKS "${__FILEDIR__}"

; Runs installer.ps1 with ACTION, as text so that no policy on script files stops it.
!macro KT_RUN ACTION
  InitPluginsDir
  File "/oname=$PLUGINSDIR\kt-installer.ps1" "${KT_HOOKS}\installer.ps1"
  System::Call 'kernel32::SetEnvironmentVariable(t "KT_INSTALLER", t "$PLUGINSDIR\kt-installer.ps1")'
  System::Call 'kernel32::SetEnvironmentVariable(t "KT_APP_PYTHON", t "$INSTDIR\python\")'
  System::Call 'kernel32::SetEnvironmentVariable(t "KT_WORKERS_FILE", t "$PLUGINSDIR\kt-workers.txt")'
  nsExec::Exec `"$SYSDIR\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -Command "& ([scriptblock]::Create([IO.File]::ReadAllText($$env:KT_INSTALLER))) ${ACTION}"`
  Pop $R8
!macroend

; Installs into a folder of the app's name inside a folder that holds something else,
; as the Browse button does; a path that was typed or given with /D comes without it.
!macro KT_OWN_FOLDER
  ${GetFileName} "$INSTDIR" $R7
  ${DirState} "$INSTDIR" $R8
  ${If} $R8 == 1
  ${AndIf} $R7 != "${PRODUCTNAME}"
  ${AndIfNot} ${FileExists} "$INSTDIR\${MAINBINARYNAME}.exe"
    StrCpy $INSTDIR "$INSTDIR\${PRODUCTNAME}"
    SetOutPath $INSTDIR
  ${EndIf}
!macroend

; A worker or server that starts at login runs from the app's own Python and holds its files open.
!macro NSIS_HOOK_PREINSTALL
  !insertmacro KT_OWN_FOLDER
  !insertmacro KT_RUN "before"
  ; The archive of the version before has another name.
  Delete "$INSTDIR\bundled-release\kohakuterrarium-*.tar.zst"
  Delete "$INSTDIR\bundled-release\kohakuterrarium-*.tar.zst.manifest.json"
!macroend

; winget passes /WINGET, and from then on updates the app; a setup started by hand takes that back.
!macro KT_INSTALLED_BY
  Delete "$INSTDIR\installed-by.json"
  ClearErrors
  ${GetOptions} "$CMDLINE" "/WINGET" $R8
  ${IfNot} ${Errors}
    FileOpen $R8 "$INSTDIR\installed-by.json" w
    FileWrite $R8 '{"manager": "winget", "package": "KohakuLab.KohakuTerrarium"}'
    FileClose $R8
  ${EndIf}
!macroend

; Starts those again that ran before the files were replaced.
!macro NSIS_HOOK_POSTINSTALL
  !insertmacro KT_INSTALLED_BY
  ClearErrors
  FileOpen $R8 "$PLUGINSDIR\kt-workers.txt" r
  ${IfNot} ${Errors}
    FileReadWord $R8 $R7 ; the byte order mark
    ${Do}
      ClearErrors
      FileReadUTF16LE $R8 $R7
      ${If} ${Errors}
        ${ExitDo}
      ${EndIf}
      ${TrimNewLines} "$R7" $R7
      ${If} $R7 != ""
        Exec '$R7'
      ${EndIf}
    ${Loop}
    FileClose $R8
  ${EndIf}
!macroend

!macro NSIS_HOOK_PREUNINSTALL
  Delete "$INSTDIR\installed-by.json"
  !insertmacro KT_RUN "before"
!macroend

; Removes what the app wrote outside its install folder when the user switched it on.
!macro NSIS_HOOK_POSTUNINSTALL
  DeleteRegKey HKCU "Software\Classes\Directory\shell\KohakuTerrarium"
  DeleteRegKey HKCU "Software\Classes\Directory\Background\shell\KohakuTerrarium"
  ${If} $UpdateMode <> 1
    !insertmacro KT_RUN "removed"
    SendMessage ${HWND_BROADCAST} ${WM_SETTINGCHANGE} 0 "STR:Environment" /TIMEOUT=1000
    SetOutPath "$TEMP"
    RMDir "$INSTDIR"
  ${EndIf}
!macroend
