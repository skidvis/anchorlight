' meeting_hue_startup.vbs
'
' Starts meeting_hue.py with no console window and appends everything it prints
' to meeting_hue.log in the same folder.
'
' Put this file in the SAME FOLDER as meeting_hue.py, then:
'   1. Press Win+R, type   shell:startup   and hit Enter.
'   2. Right-drag this file into that folder and choose "Create shortcuts here".
'      (A shortcut, not a copy -- so it keeps pointing at the real script.)
'
' To stop it: Task Manager > Details > end the python.exe process.
' To check on it: open meeting_hue.log next to this file.

Option Explicit

Dim fso, shell, here, py, cmd
Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")

here = fso.GetParentFolderName(WScript.ScriptFullName)

If Not fso.FileExists(fso.BuildPath(here, "meeting_hue.py")) Then
    MsgBox "meeting_hue.py is not in this folder:" & vbCrLf & vbCrLf & here & _
           vbCrLf & vbCrLf & "Put this launcher next to the script.", _
           vbExclamation, "meeting hue"
    WScript.Quit 1
End If

' "python" resolves via PATH. If you installed Python without adding it to PATH,
' replace this with the full path, e.g.:
'   py = """C:\Users\you\AppData\Local\Programs\Python\Python312\python.exe"""
py = "python"

' Wait a moment for WiFi to come up -- at login the bulb is often not yet
' reachable, and the script's first action is to talk to it.
cmd = "cmd /c cd /d """ & here & """ && timeout /t 20 /nobreak >nul && " & _
      py & " meeting_hue.py >> meeting_hue.log 2>&1"

' 0 = hidden window, False = don't wait for it to finish.
shell.Run cmd, 0, False
