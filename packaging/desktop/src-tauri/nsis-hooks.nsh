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

; A worker that starts at login runs from the app's own Python and holds its files open.
!macro NSIS_HOOK_PREINSTALL
  !insertmacro KT_RUN "before"
  ; The archive of the version before has another name.
  RMDir /r "$INSTDIR\bundled-release"
!macroend

; Starts the workers again that ran before the files were replaced.
!macro NSIS_HOOK_POSTINSTALL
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
  !insertmacro KT_RUN "before"
!macroend

; Removes what the app wrote outside its install folder when the user switched it on.
!macro NSIS_HOOK_POSTUNINSTALL
  DeleteRegKey HKCU "Software\Classes\Directory\shell\KohakuTerrarium"
  DeleteRegKey HKCU "Software\Classes\Directory\Background\shell\KohakuTerrarium"
  ${If} $UpdateMode <> 1
    ; What Python compiled in there is not in the installer's list of files.
    RMDir /r "$INSTDIR\python"
    RMDir /r "$INSTDIR\bootstrap"
    RMDir /r "$INSTDIR\bundled-release"
    !insertmacro KT_RUN "removed"
    SendMessage ${HWND_BROADCAST} ${WM_SETTINGCHANGE} 0 "STR:Environment" /TIMEOUT=1000
    SetOutPath "$TEMP"
    RMDir "$INSTDIR"
  ${EndIf}
!macroend
