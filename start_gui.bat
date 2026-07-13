@if (0)==(0) echo off
cscript //nologo //e:vbscript "%~f0"
goto :EOF

Set ws = CreateObject("WScript.Shell")
ws.CurrentDirectory = CreateObject("Scripting.FileSystemObject").GetParentFolderName(WScript.ScriptFullName)
ws.Run "pythonw """ & ws.CurrentDirectory & "\Soft\ra_build_tool.pyw""", 0, False
