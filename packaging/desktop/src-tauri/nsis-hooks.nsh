!include "FileFunc.nsh"
!include "TextFunc.nsh"
!define KT_HOOKS "${__FILEDIR__}"

; Runs installer.ps1 with ACTION, as text so that no policy on script files stops it.
!macro KT_RUN ACTION
  InitPluginsDir
  File "/oname=$PLUGINSDIR\kt-installer.ps1" "${KT_HOOKS}\installer.ps1"
  File "/oname=$PLUGINSDIR\kt-remove-rest.ps1" "${KT_HOOKS}\..\..\..\src\kohakuterrarium\launcher\remove_rest.ps1"
  System::Call 'kernel32::SetEnvironmentVariable(t "KT_REMOVE_REST", t "$PLUGINSDIR\kt-remove-rest.ps1")'
  System::Call 'kernel32::SetEnvironmentVariable(t "KT_NOTE_FILE", t "$PLUGINSDIR\kt-note.txt")'
  System::Call 'kernel32::SetEnvironmentVariable(t "KT_INSTALLER", t "$PLUGINSDIR\kt-installer.ps1")'
  System::Call 'kernel32::SetEnvironmentVariable(t "KT_APP_PYTHON", t "$INSTDIR\python\")'
  System::Call 'kernel32::SetEnvironmentVariable(t "KT_WORKERS_FILE", t "$PLUGINSDIR\kt-workers.txt")'
  nsExec::Exec `"$SYSDIR\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -Command "& ([scriptblock]::Create([IO.File]::ReadAllText($$env:KT_INSTALLER))) ${ACTION}"`
  Pop $R8
!macroend

; Runs ACTION and puts what it noted into $R7.
!macro KT_ASK ACTION
  !insertmacro KT_RUN "${ACTION}"
  StrCpy $R7 ""
  ClearErrors
  FileOpen $R8 "$PLUGINSDIR\kt-note.txt" r
  ${IfNot} ${Errors}
    FileReadWord $R8 $R7 ; the byte order mark
    StrCpy $R7 ""
    ${Do}
      ClearErrors
      FileReadUTF16LE $R8 $R6
      ${If} ${Errors}
        ${ExitDo}
      ${EndIf}
      StrCpy $R7 "$R7$R6"
    ${Loop}
    FileClose $R8
  ${EndIf}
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

; Asks before anything is removed while a person still has KT open in a terminal.
!macro NSIS_HOOK_PREUNINSTALL
  ${If} $UpdateMode <> 1
  ${AndIf} $PassiveMode <> 1
  ${AndIfNot} ${Silent}
    ${Do}
      !insertmacro KT_ASK "open"
      ${If} $R7 == ""
        ${ExitDo}
      ${EndIf}
      ; MB_CANCELTRYCONTINUE | MB_ICONEXCLAMATION
      StrCpy $R7 "${PRODUCTNAME} is still open:$\r$\n$\r$\n$R7$\r$\n$\r$\nClose it and choose Try Again.$\r$\n$\r$\nContinue removes ${PRODUCTNAME} now: what is open can stop working, and the files it uses are deleted when you next sign in to Windows."
      System::Call 'user32::MessageBoxW(p $HWNDPARENT, w R7, w "${PRODUCTNAME}", i 0x36) i .R8'
      ${If} $R8 = 11 ; Continue
        ${ExitDo}
      ${ElseIf} $R8 <> 10 ; Try Again
        Abort "Nothing was removed."
      ${EndIf}
    ${Loop}
  ${EndIf}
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
    !insertmacro KT_ASK "removed"
    ${If} $R7 != ""
      DetailPrint "Still in use, deleted when you next sign in to Windows: $R7"
    ${EndIf}
    SendMessage ${HWND_BROADCAST} ${WM_SETTINGCHANGE} 0 "STR:Environment" /TIMEOUT=1000
    SetOutPath "$TEMP"
    RMDir "$INSTDIR"
  ${EndIf}
!macroend
