Set WshShell = CreateObject("WScript.Shell")
WshShell.Run "cmd /c cd /d ""C:\Users\lecam\Documents\kimi\workspace\debt-tracker"" && py app.py", 0, False
Set WshShell = Nothing
