-- Loads the diagnostic extension when the mod gets activated.
if type(extensions) == "table" and type(extensions.load) == "function" then
  extensions.load("videoRekorderDiag")
else
  load("videoRekorderDiag")
end
if type(setExtensionUnloadMode) == "function" then
  pcall(setExtensionUnloadMode, "videoRekorderDiag", "manual")
end
