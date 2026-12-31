-- Stand-in for BeamNG that follows the behaviour measured on the test PC:
-- seek snaps to key positions, the replay moves by dtReal(previous frame) * speed.
-- A view shows what was rendered last, that is the position of the previous onUpdate.
-- Usage: lua fake_game.lua <extension> <user folder> <templates> <scenario> <replay length>
local extPath, user, templates, scenario, length = arg[1], arg[2], arg[3], arg[4], tonumber(arg[5])
local realOpen, realRemove, realRename = io.open, os.remove, os.rename
local function real(p) return user .. "/" .. p:gsub("^/", "") end
io.open = function(p, m) return realOpen(real(p), m) end
function log() end
local function copy(from, to)
  local a = assert(realOpen(from, "rb")) local s = a:read("*a") a:close()
  local b = realOpen(to, "wb") if not b then return false end
  b:write(s) b:close() return true
end
FS = {}
-- every written file reaches all mods
local otherMods, ownEvents = 0, 0
local engineOnFileChanged
local function event(p) ownEvents = ownEvents + 1 engineOnFileChanged(p:lower(), "added") end
function FS:fileExists(p) local f = realOpen(real(p), "rb") if f then f:close() end return f ~= nil end
function FS:removeFile(p) return realRemove(real(p)) end
function FS:renameFile(a, b) return realRename(real(a), real(b)) end
function FS:copyFile(a, b) return copy(real(a), real(b)) end

local pos, speed, paused, nextSpeed, playing = 0, 1, true, 1, true -- the game loads replays paused
core_replay = {state = {}}
local loadedFile = "replays/2026-12-29 test map.rpl"
local loadAt
if scenario == "menu" or scenario == "enginemenu" then playing = false end
function core_replay.loadFile(name, autoplay) loadedFile, loadAt = name, os.clock() + 0.5 playing = false end
function core_replay.pause(v) paused = v end
function core_replay.setSpeed(v) nextSpeed = v if scenario ~= "lag" then speed = v end end
function core_replay.seek(f) pos = math.min(length, math.floor(f * length) + 0.0265) end
local function publishState()
  core_replay.state = {state = playing and "playback" or "inactive", positionSeconds = pos, totalSeconds = length,
    speed = math.floor(speed * 1000 + 0.5) / 1000, paused = paused, loadedFile = loadedFile}
end
local saved, rendered = 0, 0
local function image(kind, path, ext)
  local n = kind == "white" and "white" or string.format("%03d", math.max(0, math.min(255, math.floor((rendered - 0.0265) * 60 + 0.5))))
  if kind == "small" then n = "small" end
  saved = saved + 1
  return copy(templates .. "/" .. n .. "." .. ext, path)
end
local ui = {cef = true, imgui = true}
ui_visibility = {getCef = function() return ui.cef end, getImgui = function() return ui.imgui end,
  setCef = function(v) ui.cef = v end, setImgui = function(v) ui.imgui = v end}
gameplay_markerInteraction = {setMarkersVisibleTemporary = function() end}
local values = {GraphicAntialiasType = "smaa", GraphicShaderQuality = "Low", GraphicTextureQuality = 1,
  GraphicDisplayResolutions = "1920 1080", fpsLimitEnabled = true, fpsLimitBackgroundEnabled = true, UiUnits = "metric"}
local shaderDuringRender
settings = {getValue = function(k) return values[k] end,
  setValue = function(k, v) values[k] = v end,
  setState = function(t) for k, v in pairs(t) do if k ~= "GraphicTextureQuality" then values[k] = v end end end,
  getValuesCopy = function() local c = {} for k, v in pairs(values) do c[k] = v end return c end}
core_settings_graphic = {getOverallQualityPresets = function() return {
  Low = {GraphicShaderQuality = "Low", GraphicTextureQuality = 1},
  Ultra = {name = "Ultra", settings = {GraphicShaderQuality = "Ultra", GraphicTextureQuality = 4,
    GraphicDisplayResolutions = "1 1", Unknown = 3}}} end}
local vars, cover = {["$pref::TS::detailAdjust"] = 1.5, ["$pref::Terrain::lodScale"] = 0.75}, 1
VariableRegistry = {get = function(k) return vars[k] end, set = function(k, v) vars[k] = v end}
function getGroundCoverScale() return cover end
function setGroundCoverScale(v) cover = v end
function flushGroundCoverGrids() end
local hooked = {}
function onFileChanged(p, t) extensions.hook("onFileChanged", p, t) end
extensions = {hook = function(name) if name == "onFileChanged" then otherMods = otherMods + 1 end end, unload = function(n) rawset(_G, n, nil) end,
  hookUpdate = function(name) hooked[name] = core_camera[name] end}
videoRekorderDiag = {}
local views = {main = {currentExposure = 0.7, frustum = {getFarDist = function() return 3000 end}}}
RenderViewManagerInstance = {}
function RenderViewManagerInstance:getView(n) return views[n] end
function RenderViewManagerInstance:destroyView(v) for k, x in pairs(views) do if x == v then views[k] = nil end end end
function RenderViewManagerInstance:getOrCreateView(n)
  if scenario == "noview" then error("no view") end
  local v = {currentExposure = 0}
  function v:saveToDisk(p)
    local ext = p:match("%.(%w+)$")
    if ext ~= "png" then os.exit(3) end -- the real game ends with a fatal assert
    shaderDuringRender = values.GraphicShaderQuality .. values.GraphicTextureQuality
    local t0 = os.clock()
    if ext == "png" then while os.clock() - t0 < (scenario:find("^engine") and 0.06 or 0.002) do end end -- compressing takes longer
    local bad = scenario == "bright" or v.currentExposure ~= 0.7
    local ok = image(bad and "white" or "ok", real(p), ext)
    event(p)
    return ok
  end
  views[n] = v
  return v
end
scenetree = {findObject = function() return {autoExposure = true} end}
local smallWindow = scenario == "enginegpu" or scenario == "enginesmall"
screenshot = {doScreenshot = function(_, _, base, ext) image(smallWindow and "small" or "ok", real(base .. "." .. ext), ext) end}
local cameraTime, cameraName = 0, "orbit"
-- saving on the main thread is slow, the engine saves in the background with "cores" threads
local shotJobs, shotId, mostAtOnce = {}, 100, 0
screenshot.screenshotTaken = function(id) error("unknown job " .. id) end
screenshot.screenshotSaved = function(id) error("unknown job " .. id) end
screenshot.screenshotProgress = function(id) error("unknown job " .. id) end
if scenario:find("^engine") then
  function getMaxSafeScreenshotSuperSampling() return scenario == "enginegpu" and 1 or 9 end
  function createScreenshot2(p)
    assert(p.filename and p.bufferType == "color" and p.tiles == 1 and p.superSampling == (smallWindow and 2 or 1))
    if scenario == "enginecrash" then os.exit(3) end
    shotId = shotId + 1
    shotJobs[#shotJobs + 1] = {id = shotId, p = p, phase = "queue"}
    return shotId
  end
end
local function runShots(afterRender)
  local clock, busy = os.clock(), 0
  for i = #shotJobs, 1, -1 do
    local j = shotJobs[i]
    if afterRender and j.phase == "queue" then
      j.phase, j.pos, j.ready = "saving", rendered, clock + (scenario == "engineslow" and 0.1 or 0.03) + (j.id % 3) * 0.01
      screenshot.screenshotTaken(j.id)
      screenshot.screenshotProgress(j.id, 10, "")
    elseif j.phase == "saving" and clock >= j.ready then
      local now = rendered
      rendered = j.pos
      local ext = j.p.writeJPG and "jpg" or "png"
      image("ok", real(j.p.filename .. "." .. ext), ext)
      rendered = now
      event("/" .. j.p.filename .. "." .. ext)
      table.remove(shotJobs, i)
      screenshot.screenshotSaved(j.id, 0, j.p.filename)
    end
    if j.phase == "saving" then busy = busy + 1 end
  end
  mostAtOnce = math.max(mostAtOnce, busy)
end
core_camera = {getQuat = function() return {x = 0, y = 0, z = 0, w = 1} end, getPosition = function() return {} end,
  getFovDeg = function() return 60 end, getActiveCamName = function() return cameraName end,
  setByName = function(player, name) assert(player == 0) cameraName = name end,
  onPreRender = function(dtReal)
    cameraTime = cameraTime + dtReal
  end}
extensions.hookUpdate("onPreRender")
function Point2I() return {} end
function RectI() return {} end
function QuatF() return {getMatrix = function() return {setPosition = function() end} end} end
Frustum = {construct = function() return {} end}
setmetatable(_G, {__index = function(_, k) error("undefined global " .. tostring(k), 2) end})

-- a crash of an earlier recording left changed settings behind
if scenario == "restore" then values.GraphicShaderQuality = "Ultra" end
engineOnFileChanged = onFileChanged -- the engine keeps this reference
local M = assert(loadfile(extPath))()
local dt, n = 0.01, 0
local last = os.clock()
while true do
  n = n + 1
  local function move()
  if playing and not paused then
    pos = pos + dt * speed
    if pos >= length then pos = length playing = scenario == "stayopen" end
  end
  speed = nextSpeed
  end
  if scenario ~= "movelate" then move() end
  if scenario == "orphan" then
    dt = 0.05
  else
    -- uneven frame times like in a real game
    local want = 0.002 + (n % 7) * 0.0006
    -- with a late speed change use the small variation that was measured in the real game
    if scenario == "slow" then want = 0.02 + (n % 5) * 0.004 end
    if scenario == "lag" then want = 0.006 + (n % 7) * 0.0001 end
    repeat local now = os.clock() until now - last >= want
    local now = os.clock()
    dt, last = now - last, now
    if scenario == "lag" then dt = want end -- independent of the load on this computer
  end
  if loadAt and os.clock() > loadAt then loadAt, playing, pos, paused = nil, true, 0, true end
  publishState()
  M.onUpdate(dt, paused and 0 or dt * speed, dt)
  if scenario == "movelate" then move() end
  hooked.onPreRender(dt, dt * speed, dt)
  M.onPreRender(dt, dt * speed, dt)
  rendered = pos
  runShots(true)
  if scenario == "crash" and saved > 200 then os.exit(1) end
  local f = realOpen(user .. "/stop.txt", "r")
  if f then f:close() break end
  if scenario == "orphan" and n > 20000 then break end
end
local r = realOpen(user .. "/end.txt", "w")
local steps = {string.format("%.2f", cameraTime)}
r:write(string.format("events=%d,%d camera=%s during=%s after=%s%s lod=%g,%g,%g display=%s limit=%s ", ownEvents,
  otherMods, table.concat(steps, ","), tostring(shaderDuringRender), values.GraphicShaderQuality,
  values.GraphicTextureQuality, vars["$pref::TS::detailAdjust"], vars["$pref::Terrain::lodScale"], cover,
  values.GraphicDisplayResolutions, tostring(values.fpsLimitEnabled and values.fpsLimitBackgroundEnabled)))
r:write(string.format("most=%d cam=%s ", mostAtOnce, cameraName))
r:write(string.format("ui=%s,%s diag=%s view=%s speed=%g", tostring(ui.cef), tostring(ui.imgui),
  tostring(rawget(_G, "videoRekorderDiag")), tostring(views.videoRekorder), nextSpeed))
r:close()
