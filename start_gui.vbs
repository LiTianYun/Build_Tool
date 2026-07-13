Set fso = CreateObject("Scripting.FileSystemObject")
dir = fso.GetParentFolderName(WScript.ScriptFullName)
Set shell = CreateObject("WScript.Shell")
' pythonw 无控制台, 0=隐藏, False=不等待
shell.Run "pythonw """ & dir & "\Soft\ra_build_tool.pyw""", 0, False
