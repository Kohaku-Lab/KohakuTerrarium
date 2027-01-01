; The setup program of KT for the terminal, which winget installs: what install.ps1 does,
; with the runtime and the release inside. Built by build_setup.py, which gives
; VERSION, NUMBERS (x.x.x.x), ID (the folder of the runtime), ICON, PICTURES and OUT.
;
; It never replaces a file that a running KT uses: each runtime has its own folder, and
; the launcher deletes older ones once nothing runs from them.

Unicode true
RequestExecutionLevel user
SetCompressor /SOLID lzma
ManifestDPIAware true

!include "LogicLib.nsh"
!include "MUI2.nsh"
!include "x64.nsh"

!define NAME "KohakuTerrarium for the terminal"
Name "${NAME}"
OutFile "${OUT}"
BrandingText "KohakuTerrarium ${VERSION}"
ShowInstDetails show
ShowUninstDetails show
VIProductVersion "${NUMBERS}"
VIAddVersionKey "ProductName" "${NAME}"
VIAddVersionKey "ProductVersion" "${VERSION}"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "FileDescription" "Setup of ${NAME}"
VIAddVersionKey "CompanyName" "Kohaku-Lab"
VIAddVersionKey "LegalCopyright" "Kohaku-Lab"

; ...\runtime of KT's folder, the runtimes in it, and the one of this setup.
Var Runtime
Var Terminal
Var Own

; The pictures of the desktop app's setup.
!define MUI_ICON "${ICON}"
!define MUI_UNICON "${ICON}"
!include "${PICTURES}\fit.nsh"
!define MUI_HEADERIMAGE
!define MUI_HEADERIMAGE_BITMAP "${PICTURES}\head.bmp"
!define MUI_HEADERIMAGE_UNBITMAP "${PICTURES}\head.bmp"
!define MUI_WELCOMEFINISHPAGE_BITMAP "${PICTURES}\side.bmp"
!define MUI_CUSTOMFUNCTION_GUIINIT FitPictures
!define MUI_CUSTOMFUNCTION_UNGUIINIT un.FitPictures
!define MUI_FINISHPAGE_TITLE "KohakuTerrarium is installed"
!define MUI_FINISHPAGE_TEXT "Open a new terminal and type:  kt$\r$\n$\r$\nA KT that is still open goes on with the version it was started with."
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

!macro SET NAME TEXT
  System::Call 'kernel32::SetEnvironmentVariable(t "${NAME}", t "${TEXT}")'
!macroend

; Runs the launcher of the runtime $Own with WORDS; $0 is its exit code.
!macro LAUNCHER WORDS
  !insertmacro SET "PYTHONPATH" "$Own\bootstrap"
  !insertmacro SET "PYTHONNOUSERSITE" "1"
  !insertmacro SET "KT_PYTHON" "$Own\python\python.exe"
  !insertmacro SET "KT_BOOTSTRAP_DIR" "$Own\bootstrap"
  !insertmacro SET "KT_LAUNCHER_TERMINAL" "1"
  ; what it says is shown line by line, not at its end
  !insertmacro SET "PYTHONUNBUFFERED" "1"
  nsExec::ExecToLog '"$Own\python\python.exe" -P -m kohakuterrarium.launcher ${WORDS}'
  Pop $0
!macroend

Function FitPictures
  !insertmacro KT_FIT_HEAD
  !insertmacro KT_FIT_SIDE
FunctionEnd

Function un.FitPictures
  !insertmacro KT_FIT_HEAD
FunctionEnd

Function .onInit
  ${IfNot} ${IsNativeAMD64}
    MessageBox MB_ICONSTOP "KohakuTerrarium ships for 64-bit x86 Windows only." /SD IDOK
    SetErrorLevel 3
    Quit
  ${EndIf}
FunctionEnd

Section
  ReadEnvStr $Runtime KT_CONFIG_DIR
  ${If} $Runtime == ""
    StrCpy $Runtime "$PROFILE\.kohakuterrarium"
  ${EndIf}
  StrCpy $Runtime "$Runtime\runtime"
  StrCpy $Terminal "$Runtime\terminal"
  InitPluginsDir
  StrCpy $Own "$Terminal\${ID}"
  StrCpy $0 1
  ${If} ${FileExists} "$Own\archive.sha256"
    !insertmacro LAUNCHER "--no-exec"
  ${EndIf}
  ${If} $0 == 0
    DetailPrint "The runtime is already in place."
  ${Else}
    ${If} ${FileExists} "$Own\*.*"
      System::Call 'kernel32::GetTickCount() i .R0'
      StrCpy $Own "$Own-$R0"
    ${EndIf}
    ; unpacked beside the runtimes, moved there once complete
    RMDir /r "$Runtime\terminal.new"
    SetOutPath "$Runtime\terminal.new\kt-runtime"
    ClearErrors
    File /r "kt-runtime\*.*"
    SetOutPath "$PLUGINSDIR"
    ${If} ${Errors}
      RMDir /r "$Runtime\terminal.new"
      SetErrorLevel 4
      Abort "The files could not be written to $Runtime."
    ${EndIf}
    CreateDirectory "$Terminal"
    ; a virus scanner may still read the new files
    StrCpy $R1 0
    ${Do}
      ClearErrors
      Rename "$Runtime\terminal.new\kt-runtime" "$Own"
      ${IfNot} ${Errors}
        ${ExitDo}
      ${EndIf}
      IntOp $R1 $R1 + 1
      ${If} $R1 > 40
        SetErrorLevel 4
        Abort "The runtime could not be put into $Terminal."
      ${EndIf}
      Sleep 500
    ${Loop}
    RMDir /r "$Runtime\terminal.new"
  ${EndIf}

  SetOutPath "$PLUGINSDIR\release"
  File "release\*.*"
  SetOutPath "$PLUGINSDIR"
  WriteUninstaller "$Terminal\uninstall.exe"
  !insertmacro SET "KT_BUNDLED_RELEASE_DIR" "$PLUGINSDIR\release"
  !insertmacro LAUNCHER "--install --bundled --add-commands"
  ${If} $0 != 0
    SetErrorLevel 5
    Abort "KohakuTerrarium did not install (code $0). What was installed before still works."
  ${EndIf}
SectionEnd

; `kt self-uninstall` removes everything, also this program and its entry in the list of
; apps. It deletes the files when it has ended itself.
Section "un.Remove"
  SetOutPath "$TEMP"
  StrCpy $Terminal "$INSTDIR"
  ClearErrors
  FileOpen $1 "$Terminal\current" r
  ${IfNot} ${Errors}
    FileRead $1 $2 64
    FileClose $1
    ${Do}
      StrCpy $3 $2 1 -1
      ${If} $3 != "$\n"
      ${AndIf} $3 != "$\r"
        ${ExitDo}
      ${EndIf}
      StrCpy $2 $2 -1
    ${Loop}
  ${EndIf}
  StrCpy $Own "$Terminal\$2"
  StrCpy $0 "error"
  ${If} $2 != ""
    DetailPrint "Looking for what KohakuTerrarium put on this computer. This can take a few minutes..."
    !insertmacro LAUNCHER "self-uninstall --yes"
  ${EndIf}
  ${If} $0 == "error"
    ; nothing here starts any more: what this setup brought goes
    DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\KohakuTerrarium-terminal"
    RMDir /r "$Terminal"
  ${ElseIf} $0 != 0
    SetErrorLevel 5
    Abort "KohakuTerrarium was not removed (code $0). End what still runs and try again."
  ${EndIf}
  DetailPrint "Deleting the files..."
  StrCpy $R1 0
  ${DoWhile} ${FileExists} "$Terminal\*.*"
    IntOp $R1 $R1 + 1
    ${If} $R1 > 360
      ${ExitDo}
    ${EndIf}
    Sleep 500
  ${Loop}
SectionEnd
