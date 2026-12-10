' 启动小羽桌宠（无控制台窗口）
Option Explicit
Dim fso, sh, py, script
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")

script = fso.BuildPath(fso.GetParentFolderName(WScript.ScriptFullName), "main.py")

py = "D:\soft\Python313\pythonw.exe"
If Not fso.FileExists(py) Then
    py = "pythonw.exe"
End If

sh.CurrentDirectory = fso.GetParentFolderName(WScript.ScriptFullName)
sh.Run """" & py & """ """ & script & """", 0, False
