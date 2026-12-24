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
  InitPluginsDir
  File "/oname=$PLUGINSDIR\python-runtime.json" "${KT_HOOKS}\..\python-runtime.json"
  System::Call 'kernel32::SetEnvironmentVariable(t "KT_NEW_PYTHON", t "$PLUGINSDIR\python-runtime.json")'
  !insertmacro KT_RUN "before-install"
  ; The archive of the version before has another name.
  Delete "$INSTDIR\bundled-release\kohakuterrarium-*.tar.zst"
  Delete "$INSTDIR\bundled-release\kohakuterrarium-*.tar.zst.manifest.json"
!macroend

; Names the publisher in the list of apps, and starts those again that ran before the files
; were replaced. bundle.publisher would also name the registry key that remembers the folder.
!macro NSIS_HOOK_POSTINSTALL
  WriteRegStr SHCTX "${UNINSTKEY}" "Publisher" "Kohaku-Lab"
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
  ${If} $UpdateMode <> 1
    !insertmacro KT_RUN "leave"
  ${EndIf}
!macroend

; Removes what the app wrote outside its install folder when the user switched it on.
!macro NSIS_HOOK_POSTUNINSTALL
  DeleteRegKey HKCU "Software\Classes\Directory\shell\KohakuTerrarium"
  DeleteRegKey HKCU "Software\Classes\Directory\Background\shell\KohakuTerrarium"
  ${If} $UpdateMode <> 1
    !insertmacro KT_RUN "removed"
    ; What setup.exe wrote down about itself: a later .msi would install into that folder.
    ; An installed .msi has values of its own in the same key.
    ReadRegStr $R7 HKCU "${MANUPRODUCTKEY}" ""
    ${If} $R7 == $INSTDIR
      DeleteRegValue HKCU "${MANUPRODUCTKEY}" ""
      DeleteRegValue HKCU "${MANUPRODUCTKEY}" "Installer Language"
      DeleteRegKey /ifempty HKCU "${MANUPRODUCTKEY}"
      DeleteRegKey /ifempty HKCU "${MANUKEY}"
    ${EndIf}
    SendMessage ${HWND_BROADCAST} ${WM_SETTINGCHANGE} 0 "STR:Environment" /TIMEOUT=1000
    SetOutPath "$TEMP"
    RMDir "$INSTDIR"
  ${EndIf}
!macroend
