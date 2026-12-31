extensions.load("videoRekorder")
if type(setExtensionUnloadMode) == "function" then
  pcall(setExtensionUnloadMode, "videoRekorder", "manual")
end
