-- Renders a replay frame by frame. The helper program next to the game creates
-- the job, packs and encodes the images and deletes them afterwards.
--
-- Facts this relies on (measured in 0.41 on the test PC):
-- * core_replay.seek only reaches coarse key positions, about one per second.
-- * The replay advances per rendered frame by dtReal of the previous frame * speed,
--   so a chosen speed moves it by exactly one video frame.
-- * A fresh render view starts with a wrong exposure. One view is therefore kept
--   for the whole job and takes over the exposure of the main view.
-- * dtReal is limited by the game, so real durations need os.clock.
-- * Saving blocks the game, and only PNG works (.bmp ends the game).
-- * Every written file triggers onFileChanged in all mods.
-- Everything that is not proven yet is tested at runtime and has a fallback.
local M = {}
M.dependencies = {"core_camera", "core_replay"}

local TAG = "videoRekorder"
local VERSION = 6
local ROOT = "/videoRekorder/"
local JOB_FILE = ROOT .. "job.txt"
local HEARTBEAT_FILE = ROOT .. "heartbeat.txt"
local GAME_FILE = ROOT .. "game.txt"
local RESTORE_FILE = ROOT .. "restore.txt"

local TIME_TOLERANCE = 0.0015 -- seconds of replay time
local HEARTBEAT_TIMEOUT = 60  -- seconds without a sign of life from the helper
local MAX_FAILED = 10         -- images in a row that could not be saved

local unpackArgs = rawget(_G, "unpack") or table.unpack
local now = os.clock

local job, runner
local dtLast = 1 / 30
local lastPoll, loadedAt = 0, now()
local restoreChecked, infoWritten = false, false
local view, uiState, cameraHook, fileHook
local heartbeat = {text = nil, seen = 0}
local stopReason
local lastGameText

---------------------------------------------------------------- files

local function readText(path)
  local f = io.open(path, "r")
  if not f then return nil end
  local s = f:read("*a")
  f:close()
  return s
end

local function writeText(path, text, mode)
  local f = io.open(path, mode or "w")
  if not f then return false end
  f:write(text)
  f:close()
  return true
end

local function out(fmt, ...)
  local msg = select("#", ...) > 0 and string.format(fmt, ...) or fmt
  log("I", TAG, msg)
  if job then writeText(job.dir .. "log.txt", string.format("[%.2f] %s\n", now(), msg), "a") end
end

local function clean(v) return (tostring(v == nil and "" or v):gsub("[;=\r\n]", " ")) end

-- One line; the trailing ";end" tells the reader that the line is complete.
local function setStatus(state, detail)
  job.state = state
  writeText(job.dir .. "status.txt", string.format(
    "state=%s;frame=%d;total=%d;method=%s;format=%s;replay=%s;detail=%s;hint=%s;beat=%d;end",
    state, job.done or 0, job.total or 0, clean(job.method), clean(job.format),
    clean(job.replay), clean(detail), clean(job.hint), job.beat or 0))
end

-- While waiting for the program: shows now and then that the game is still alive.
local lastBeat = 0
local function beat(state, detail)
  if now() - lastBeat > 1 then
    lastBeat = now()
    job.beat = (job.beat or 0) + 1
    setStatus(state, detail)
  end
end

local function parseJob(text)
  local j = {}
  for key, value in text:gmatch("([%w_]+)=([^\r\n]*)") do j[key] = value end
  if not j.id or j.complete ~= "1" or not j.id:match("^[%w_]+$") then return nil end
  j.fps = tonumber(j.fps) or 60
  j.width = tonumber(j.width) or 2560
  j.height = tonumber(j.height) or 1440
  j.substeps = math.max(1, math.floor(tonumber(j.substeps) or 1))
  j.maxSeconds = tonumber(j.maxSeconds) or 0
  j.maxPending = math.max(10, math.floor(tonumber(j.maxPending) or 200))
  j.warmup = tonumber(j.warmup) or 2
  j.limit = 1
  j.maxParallel = math.max(1, math.min(16, math.floor(tonumber(j.maxParallel) or 3)))
  j.jpg = j.imageFormat == "jpg"
  j.upscale = j.upscale == "1"
  j.sound = j.sound == "1"
  j.format = j.jpg and "jpg" or "png"
  j.dir = ROOT .. j.id .. "/"
  return j
end

---------------------------------------------------------------- waiting

local function waitFrames(n) for _ = 1, n do coroutine.yield() end end

local function waitUntil(fn, seconds)
  local t0 = now()
  while not fn() do
    if now() - t0 > seconds then return false end
    coroutine.yield()
  end
  return true
end

---------------------------------------------------------------- settings of the game

local DISPLAY_KEYS = {"Display", "Resolution", "Fullscreen", "Monitor", "Refresh", "Adapter", "Gpu", "GPU", "Window"}

local function isGraphicsKey(key)
  if type(key) ~= "string" or not (key:find("^Graphic") or key:find("^PostFX")) then return false end
  for _, word in ipairs(DISPLAY_KEYS) do
    if key:find(word, 1, true) then return false end
  end
  return true
end

local function plain(v)
  local t = type(v)
  return t == "number" or t == "boolean" or t == "string"
end

local DETAIL_VARS = {"$pref::TS::detailAdjust", "$pref::Terrain::lodScale"}

local snapshot -- {settings = {...}, vars = {...}, groundCover = n}

local function encodeValue(v)
  if type(v) == "number" then return "n" .. string.format("%.17g", v) end
  if type(v) == "boolean" then return "b" .. tostring(v) end
  return "s" .. tostring(v)
end

local function decodeValue(s)
  local kind, rest = s:sub(1, 1), s:sub(2)
  if kind == "n" then return tonumber(rest) end
  if kind == "b" then return rest == "true" end
  return rest
end

-- Written to disk first, so that a crash cannot leave changed settings behind.
local function saveSettings()
  snapshot = {settings = {}, vars = {}}
  local lines = {}
  for key, value in pairs(settings.getValuesCopy()) do
    if plain(value) and not tostring(value):find("[\r\n]") then
      snapshot.settings[key] = value
      if isGraphicsKey(key) then lines[#lines + 1] = "S" .. key .. "=" .. encodeValue(value) end
    end
  end
  pcall(function()
    for _, name in ipairs(DETAIL_VARS) do
      local value = VariableRegistry.get(name)
      if value ~= nil then
        snapshot.vars[name] = value
        lines[#lines + 1] = "V" .. name .. "=" .. encodeValue(value)
      end
    end
    snapshot.groundCover = getGroundCoverScale()
    lines[#lines + 1] = "G=" .. encodeValue(snapshot.groundCover)
  end)
  table.sort(lines)
  writeText(job.dir .. "settings_before.txt", table.concat(lines, "\n") .. "\n")
  if not writeText(RESTORE_FILE, table.concat(lines, "\n") .. "\nend\n") then
    snapshot = nil
    error("graphics settings could not be saved")
  end
  out("saved %d graphics settings", #lines)
end

local function applySettings(values)
  local ok = pcall(settings.setState, values)
  for key, value in pairs(values) do
    if not ok or settings.getValue(key) ~= value then pcall(settings.setValue, key, value) end
  end
end

-- Extra keys that only get changed while rendering; they join the restore file.
local function override(key, value)
  local before = snapshot.settings[key]
  if before == nil or type(before) ~= type(value) or before == value then return end
  local text = (readText(RESTORE_FILE) or ""):gsub("end%s*$", "")
  writeText(RESTORE_FILE, text .. "S" .. key .. "=" .. encodeValue(before) .. "\nend\n")
  applySettings({[key] = value})
  out("changed %s: %s -> %s", key, tostring(before), tostring(settings.getValue(key)))
end

local function restoreSettings()
  local text = readText(RESTORE_FILE)
  if not text or not text:find("end%s*$") then return end
  local changed, count = {}, 0
  for line in text:gmatch("[^\r\n]+") do
    local kind, key, raw = line:match("^([SVG])([^=]*)=(.*)$")
    local value = raw and decodeValue(raw)
    if kind == "S" then
      if settings.getValue(key) ~= value then
        changed[key] = value
        count = count + 1
      end
    elseif kind == "V" then
      pcall(function() VariableRegistry.set(key, value) end)
    elseif kind == "G" then
      pcall(function()
        if getGroundCoverScale() ~= value then
          setGroundCoverScale(value)
          flushGroundCoverGrids()
        end
      end)
    end
  end
  if count > 0 then applySettings(changed) end
  local wrong = {}
  for key, value in pairs(changed) do
    if settings.getValue(key) ~= value then wrong[#wrong + 1] = key end
  end
  FS:removeFile(RESTORE_FILE)
  snapshot = nil
  out("restored %d settings, not restored: %s", count, #wrong > 0 and table.concat(wrong, " ") or "none")
end

-- The layout of the presets is not documented. Accept named tables that contain
-- known graphics settings, either directly or in a sub table.
local function findPresets()
  local result = {}
  pcall(function()
    local known = settings.getValuesCopy()
    local function pick(t)
      local values, n = {}, 0
      for key, value in pairs(t) do
        if isGraphicsKey(key) and known[key] ~= nil and plain(value) then
          values[key] = value
          n = n + 1
        end
      end
      return n >= 2 and values or nil, n
    end
    for key, preset in pairs(core_settings_graphic.getOverallQualityPresets()) do
      if type(preset) == "table" then
        local values, n = pick(preset)
        for _, sub in pairs(preset) do
          if type(sub) == "table" then
            local subValues, m = pick(sub)
            if subValues and m > n then values, n = subValues, m end
          end
        end
        local name = preset.name or preset.label or preset.id or key
        if values then result[clean(name)] = {values = values, count = n} end
      end
    end
  end)
  return result
end

local DETAILS = {
  high = {3, 0.3, 2},
  max = {20, 0.001, 8}, -- the values of the game's own "huge screenshot"
}

local function raiseQuality()
  local changed = false
  local preset = job.preset and job.preset ~= "" and findPresets()[job.preset]
  if preset then
    applySettings(preset.values)
    local differs = 0
    for key, value in pairs(preset.values) do
      if settings.getValue(key) ~= value then differs = differs + 1 end
    end
    out("preset %s applied: %d values, %d not accepted", job.preset, preset.count, differs)
    changed = true
  elseif job.preset and job.preset ~= "" then
    out("preset %s not found", job.preset)
  end
  local detail = DETAILS[job.detail]
  if detail and snapshot.groundCover then
    VariableRegistry.set(DETAIL_VARS[1], math.max(tonumber(snapshot.vars[DETAIL_VARS[1]]) or 0, detail[1]))
    VariableRegistry.set(DETAIL_VARS[2], math.min(tonumber(snapshot.vars[DETAIL_VARS[2]]) or 1, detail[2]))
    setGroundCoverScale(math.max(tonumber(snapshot.groundCover) or 1, detail[3]))
    flushGroundCoverGrids()
    changed = true
  end
  -- brakes that make no sense while rendering offline; ignored if the key does not exist
  override("fpsLimitEnabled", false)
  override("fpsLimitBackgroundEnabled", false) -- 30 FPS as soon as another window is in front
  override("vsync", false)
  return changed
end

-- Tells the program what this game offers. Also useful to analyse problems.
local function writeInfo()
  local lines = {"version=" .. VERSION}
  local names = {}
  for name, preset in pairs(findPresets()) do names[#names + 1] = name .. "|" .. preset.count end
  table.sort(names)
  lines[#lines + 1] = "presets=" .. table.concat(names, ",")
  pcall(function()
    local keys = {}
    for key, value in pairs(settings.getValuesCopy()) do
      if type(key) == "string" and plain(value) and (isGraphicsKey(key) or key:lower():find("fps")
        or key:lower():find("vsync") or key:lower():find("sleep") or key:find("^Audio")) then
        keys[#keys + 1] = "setting " .. key .. " = " .. tostring(value)
      end
    end
    table.sort(keys)
    for _, line in ipairs(keys) do lines[#lines + 1] = line end
    local function dump(prefix, t, depth)
      for key, value in pairs(t) do
        if type(value) == "table" and depth < 3 then dump(prefix .. "." .. tostring(key), value, depth + 1)
        else lines[#lines + 1] = "preset" .. prefix .. "." .. tostring(key) .. " = " .. tostring(value) end
      end
    end
    for key, value in pairs(core_camera) do
      if type(value) == "function" and key:find("^set") then lines[#lines + 1] = "camera function " .. key end
    end
    dump("", core_settings_graphic.getOverallQualityPresets(), 0)
  end)
  writeText(ROOT .. "info.txt", table.concat(lines, "\n") .. "\nend\n")
end

---------------------------------------------------------------- replay

local function inPlayback() return core_replay.state and core_replay.state.state == "playback" end
local function position() return tonumber(core_replay.state.positionSeconds) or 0 end

local function hold()
  core_replay.pause(true)
  -- pausing needs a moment to arrive; afterwards the position must stand still
  local last, still = position(), 0
  waitUntil(function()
    local p = position()
    still = p == last and still + 1 or 0
    last = p
    if core_replay.state.paused == false then core_replay.pause(true) still = 0 end
    return still >= 2
  end, 10)
end

local function speedFor(distance) return math.max(0.0001, math.min(16, distance / math.max(dtLast, 0.001))) end

local function sameFile(a, b)
  local function name(v) return tostring(v or ""):lower():gsub("\\", "/"):gsub("^/", "") end
  return name(a) == name(b)
end

local function activeCamera()
  local ok, name = pcall(core_camera.getActiveCamName)
  return ok and name or nil
end

-- For the queue: opens the replay, the game loads the matching level by itself.
local function openReplay()
  if (job.replayFile or "") == "" then return end
  if not inPlayback() or not sameFile(core_replay.state.loadedFile, job.replayFile) then
    setStatus("load")
    out("loading %s", job.replayFile)
    core_replay.loadFile(job.replayFile, false)
    if not waitUntil(function()
      return inPlayback() and sameFile(core_replay.state.loadedFile, job.replayFile)
        and (tonumber(core_replay.state.totalSeconds) or 0) > 0
    end, 600) then error("replay could not be opened") end
    -- textures and vehicles still arrive after the loading screen
    local t0 = now()
    while now() - t0 < 10 do coroutine.yield() end
  end
  if (job.camera or "") ~= "" and activeCamera() ~= job.camera then
    if type(core_camera.setByName) == "function" then
      pcall(core_camera.setByName, 0, job.camera)
      waitFrames(10)
    end
    out("camera wanted=%s active=%s", job.camera, tostring(activeCamera()))
  end
end

-- Slow and exact: move, then stop. Used to reach the start and by the fallback.
local function advanceTo(target)
  local idle = 0
  while target - position() > TIME_TOLERANCE do
    if not inPlayback() then return false end
    local from = position()
    core_replay.setSpeed(speedFor(target - from))
    coroutine.yield() -- in case a new speed is taken over one frame late
    core_replay.setSpeed(speedFor(target - from))
    core_replay.pause(false)
    for _ = 1, 5 do
      coroutine.yield()
      if not inPlayback() then return false end
      if position() ~= from then break end
    end
    hold()
    idle = position() > from and 0 or idle + 1
    if idle > 0 and from >= job.length - 1 then return false end
    if idle > 40 then error("replay does not advance at " .. from .. " s") end
  end
  return true
end

local function goToStart()
  hold()
  if (job.start or "current") == "current" then return end
  local seconds = math.max(0, math.min(job.length, tonumber(job.start) or 0))
  -- seek is coarse and may land behind the target, so approach it from before
  for _, before in ipairs({0, 1.2, 2.5, 5}) do
    core_replay.seek(math.max(0, seconds - before) / job.length)
    waitFrames(5)
    hold()
    if position() <= seconds + 0.02 or seconds - before <= 0 then break end
  end
  if not advanceTo(seconds) then error("start position is behind the end of the replay") end
end

---------------------------------------------------------------- render view

local function mainExposure()
  local localExposure = scenetree.findObject("PostEffectLocalExposureObject")
  if not localExposure then return nil, nil end
  if localExposure.autoExposure ~= true then return localExposure.manualEV, nil end
  local main = RenderViewManagerInstance:getView("main")
  return nil, main and main.currentExposure
end

local function updateView()
  if not view then
    view = RenderViewManagerInstance:getOrCreateView(TAG)
    view.luaOwned = true
    view.renderCubemap = false
    view.resolution = Point2I(job.width, job.height)
    view.viewPort = RectI(0, 0, job.width, job.height)
    view.namedTexTargetColor = TAG
    view.renderEditorIcons = false
  end
  local rot = core_camera.getQuat()
  local mat = QuatF(rot.x, rot.y, rot.z, rot.w):getMatrix()
  mat:setPosition(core_camera.getPosition())
  view.cameraMatrix = mat

  local far = 2000
  local main = RenderViewManagerInstance:getView("main")
  if main and main.frustum then far = main.frustum:getFarDist() end
  local fov = core_camera.getFovDeg()
  view.frustum = Frustum.construct(false, math.rad(fov), job.width / job.height, 0.1, far)
  view.fov = fov

  local manualEV, exposure = mainExposure()
  view.useManualEV = manualEV ~= nil
  view.manualEV = manualEV or 0
  if not manualEV and exposure and exposure > 0 then view.currentExposure = exposure end
end

local function destroyView()
  if view then
    pcall(function() RenderViewManagerInstance:destroyView(view) end)
    view = nil
  end
end

-- The camera smooths with the real frame time. That varies while rendering and makes
-- the picture tremble, so the camera gets the replay time that really passed.
local function hookCamera()
  local original = core_camera.onPreRender
  if type(original) ~= "function" then return end
  cameraHook = {original = original, calls = 0, trace = {}, fixed = 1 / job.fps, last = position()}
  local hook = cameraHook
  core_camera.onPreRender = function(...)
    hook.calls = hook.calls + 1
    local p = position()
    local step = hook.fixed or math.max(1e-5, math.min(0.1, p - hook.last))
    hook.last = p
    local args, n = {...}, select("#", ...)
    for i = 1, n do
      if type(args[i]) == "number" then args[i] = step end
    end
    original(unpackArgs(args, 1, n))
    -- directly after the camera moved, so view and vehicle belong to the same moment
    if view then
      local ok, err = pcall(updateView)
      if not ok then hook.error = err end
    end
    -- shows later whether a jump in the video comes from the camera of the game
    if not hook.fixed and #hook.trace < 80 then
      pcall(function()
        local c = core_camera.getPosition()
        hook.trace[#hook.trace + 1] = string.format("%.5f/%.5f/%.3f,%.3f,%.3f", p, step, c.x, c.y, c.z)
      end)
    end
  end
  waitFrames(3)
  if hook.calls == 0 and type(extensions.hookUpdate) == "function" then
    pcall(extensions.hookUpdate, "onPreRender")
    waitFrames(3)
  end
  hook.active = hook.calls > 0
  out("camera follows the replay time: %s", tostring(hook.active))
end

local function unhookCamera()
  if not cameraHook then return end
  core_camera.onPreRender = cameraHook.original
  if job and #cameraHook.trace > 0 then
    writeText(job.dir .. "camera.txt", "camera=" .. tostring(activeCamera()) .. " (position/step/x,y,z)\n"
      .. table.concat(cameraHook.trace, "\n") .. "\n")
  end
  if type(extensions.hookUpdate) == "function" then pcall(extensions.hookUpdate, "onPreRender") end
  cameraHook = nil
end

function M.onPreRender()
  if view and not (cameraHook and cameraHook.active) then pcall(updateView) end
end

-- Other mods react to every new file, which costs time per image. The engine keeps its
-- own reference to the global onFileChanged, but that one calls extensions.hook.
local function hookFileEvents()
  local original = rawget(extensions, "hook")
  if fileHook or type(original) ~= "function" then return end
  local hook = {original = original, ignored = 0, logged = 0}
  fileHook = hook
  hook.replacement = function(name, ...)
    if name == "onFileChanged" then
      local path = ...
      local own = type(path) == "string" and path:lower():gsub("\\", "/"):find("videorekorder/", 1, true)
      if hook.logged < 5 then
        hook.logged = hook.logged + 1
        log("I", TAG, "file event " .. tostring(path) .. " own=" .. tostring(own and true or false))
      end
      if own then
        hook.ignored = hook.ignored + 1
        return
      end
    end
    return original(name, ...)
  end
  rawset(extensions, "hook", hook.replacement)
end

local function unhookFileEvents()
  if fileHook and rawget(extensions, "hook") == fileHook.replacement then
    rawset(extensions, "hook", fileHook.original)
  end
  fileHook = nil
end

---------------------------------------------------------------- images

local function isValid(path)
  local f = io.open(path, "rb")
  if not f then return false end
  local size = f:seek("end") or 0
  f:seek("set", math.max(0, size - 12))
  local tail = f:read(12) or ""
  f:close()
  return size > 60 and tail:find("IEND", 1, true) ~= nil
end

-- PNG only: saveToDisk ends the whole game with a fatal assert for .bmp (0.41), and a
-- crash cannot be caught here. Never try out other formats.
local function measureSaving()
  local path = job.dir .. "check_format.png"
  local t0 = now()
  for _ = 1, 3 do
    if not view:saveToDisk(path) or not isValid(path) then return nil end
  end
  local seconds = (now() - t0) / 3
  out("saving takes %.0f ms per image", seconds * 1000)
  FS:removeFile(path)
  return seconds
end

local function framePath(i) return string.format("%sframes/frame_%06d.%s", job.dir, i, job.format) end

-- Fallback: the normal screenshot of the game, in window resolution.
local function captureMain(path)
  local base = job.dir:sub(2) .. "tmp_main"
  local file = "/" .. base .. ".png"
  for _ = 1, 3 do
    screenshot.doScreenshot(nil, nil, base, "png")
    if waitUntil(function() return FS:fileExists(file) and isValid(file) end, 10) then
      FS:renameFile(file, path)
      if not FS:fileExists(path) then
        FS:copyFile(file, path)
        FS:removeFile(file)
      end
      return FS:fileExists(path)
    end
  end
  return false
end

local function setUiHidden(hidden)
  if hidden and not uiState then
    uiState = {cef = ui_visibility.getCef(), imgui = ui_visibility.getImgui()}
    ui_visibility.setCef(false)
    ui_visibility.setImgui(false)
    pcall(function() gameplay_markerInteraction.setMarkersVisibleTemporary(false) end)
  elseif not hidden and uiState then
    ui_visibility.setCef(uiState.cef)
    ui_visibility.setImgui(uiState.imgui)
    pcall(function() gameplay_markerInteraction.setMarkersVisibleTemporary(true) end)
    uiState = nil
  end
end

---------------------------------------------------------------- screenshots of the engine

-- view:saveToDisk compresses on the main thread: 1.85 of 2.0 s per image (measured).
-- The engine's own screenshots are jobs that report "taken" and "saved" separately, so
-- several can be saved at the same time while the game already renders the next image.
-- The parameters are the ones that the game itself uses in screenshot.lua.
local shots

local function hookShots()
  if shots then return true end
  if type(rawget(_G, "createScreenshot2")) ~= "function" or type(rawget(_G, "screenshot")) ~= "table" then return false end
  shots = {taken = {}, saved = {}, own = {}, inFlight = 0, originals = {}, replacements = {}}
  local s = shots
  local function wrap(name, handler)
    local original = screenshot[name]
    if type(original) ~= "function" then return end
    s.originals[name] = original
    s.replacements[name] = function(id, ...)
      if s.own[id] == "late" then return end -- an answer nobody waits for any more
      if s.own[id] or s.requesting then return handler(id, ...) end
      return original(id, ...)
    end
    screenshot[name] = s.replacements[name]
  end
  wrap("screenshotTaken", function(id) s.taken[id] = now() end)
  wrap("screenshotSaved", function(id, result)
    s.taken[id] = s.taken[id] or now()
    s.saved[id] = {result = result, time = now()}
    s.inFlight = s.inFlight - 1
  end)
  wrap("screenshotProgress", function() end)
  return true
end

local function unhookShots()
  if not shots then return end
  for name, original in pairs(shots.originals) do
    if screenshot[name] == shots.replacements[name] then screenshot[name] = original end
  end
  shots = nil
end

-- Returns the id once the picture is taken. Saving goes on in the background.
local function takeShot(path, superSampling, jpg)
  shots.requesting = true
  local ok, id = pcall(createScreenshot2, {
    filename = path:sub(2), writeJPG = jpg == true, superSampling = superSampling, tiles = 1, overlap = 0,
    rescaleFactor = 1, upload = false, persistMetadataSidecar = false, bufferType = "color", jobType = "full",
    objectTypeWhitelistMask = 0, objectTypeBlacklistMask = 0,
    shadowCasterObjectTypeWhitelistMask = 0, shadowCasterObjectTypeBlacklistMask = 0,
  })
  shots.requesting = false
  if not ok or not id or id == 0 then return nil end
  shots.own[id] = true
  shots.inFlight = shots.inFlight + 1
  if not waitUntil(function() return shots.taken[id] end, 20) then
    shots.own[id] = "late"
    shots.inFlight = shots.inFlight - 1
    return nil
  end
  return id
end

-- A picture that could not be taken is tried again at once, the replay stands still.
local function takeShotAgain(...)
  for attempt = 1, 3 do
    local id = takeShot(...)
    if id then return id end
    out("the engine did not take the image, attempt %d", attempt)
  end
end

local function pngSize(path)
  local f = io.open(path, "rb")
  if not f then return nil end
  local head = f:read(24) or ""
  f:close()
  if #head < 24 or head:sub(2, 4) ~= "PNG" then return nil end
  local function u32(i) return ((head:byte(i) * 256 + head:byte(i + 1)) * 256 + head:byte(i + 2)) * 256 + head:byte(i + 3) end
  return u32(17), u32(21)
end

-- Tries the engine's screenshots with one image and with several at once.
-- Returns the seconds per image or nil. The marker skips this after a crash.
local function measureShots()
  local marker = ROOT .. "attempt_shots.txt"
  if (readText(marker) or ""):find("running", 1, true) then
    out("parallel saving skipped, the game stopped during the last attempt")
    return nil
  end
  local w, h = pngSize(job.dir .. "check_main.png")
  if not w or not hookShots() then return nil end
  local factor = math.max(1, math.ceil(math.max(job.width / w, job.height / h) - 0.02))
  if job.upscale then factor = 1 end -- the program enlarges the images
  if factor > 4 then return nil end
  if factor > 1 and type(rawget(_G, "getMaxSafeScreenshotSuperSampling")) == "function" then
    local ok, safe = pcall(getMaxSafeScreenshotSuperSampling, w, h, false, factor)
    if ok and tonumber(safe) and safe < factor then
      out("parallel saving not possible: factor %d needs too much graphics memory (possible: %s)", factor, tostring(safe))
      job.hint = "memory"
      return nil
    end
  end
  writeText(marker, "running")
  local result
  local function run()
    local t0 = now()
    local id = takeShot(job.dir .. "check_engine", factor, false)
    if not id then return "no answer from the engine" end
    if not waitUntil(function() return shots.saved[id] end, 60) then return "not saved" end
    local rw, rh = pngSize(job.dir .. "check_engine.png")
    if shots.saved[id].result ~= 0 or not rw then return "file missing" end
    out("engine screenshot: window %dx%d, factor %d, image %dx%d, taken after %.2f s, saved after %.2f s", w, h, factor,
      rw, rh, shots.taken[id] - t0, shots.saved[id].time - t0)
    if not job.upscale and (rw < job.width - 2 or rh < job.height - 2) then return "image too small" end
    local ids, count = {}, math.min(6, job.maxParallel)
    t0 = now()
    for i = 1, count do
      ids[i] = takeShot(job.dir .. "check_shot" .. i, factor, job.jpg)
      if not ids[i] then return "no answer from the engine" end
    end
    local taken = now() - t0
    if not waitUntil(function() return shots.inFlight == 0 end, 90) then return "not saved" end
    result = (now() - t0) / count
    out("%d at once (%s): taken after %.2f s, saved after %.2f s", count, job.format, taken, now() - t0)
    for i = 1, count do
      local file = job.dir .. "check_shot" .. i .. "." .. job.format
      if shots.saved[ids[i]].result ~= 0 or not FS:fileExists(file) then
        result = nil
        return "file missing"
      end
      FS:removeFile(file)
    end
    job.factor = factor
  end
  local problem = run()
  writeText(marker, "finished")
  if problem then out("parallel saving not possible: %s", problem) end
  return not problem and result or nil
end

-- Takes the same picture in every way. The program compares the brightness and decides.
local function chooseMethod()
  if job.method == "main" then return "main" end
  local wanted = job.method
  local okView, errView = pcall(updateView)
  local viewSeconds
  if okView then
    -- post effects of a new view need time to settle
    local t0, frames = now(), 0
    while now() - t0 < job.warmup or frames < 40 do
      frames = frames + 1
      coroutine.yield()
    end
    local path = job.dir .. "check_view.png"
    okView = pcall(function()
      viewSeconds = assert(measureSaving())
      assert(view:saveToDisk(path))
    end) and isValid(path)
    coroutine.yield()
  else
    out("render view failed: %s", tostring(errView))
  end
  if wanted == "view" and okView then return "view" end
  local okMain = captureMain(job.dir .. "check_main.png")
  local shotSeconds = okMain and measureShots() or nil
  out("check images: view=%s main=%s, seconds per image: one after the other %.2f, parallel %.2f", tostring(okView),
    tostring(okMain), viewSeconds or 0, shotSeconds or 0)
  if not okView and not okMain then error("no image could be saved") end
  if not okMain then return "view" end
  local best = okView and "view" or "main"
  if shotSeconds and (not okView or job.upscale or wanted == "engine" or shotSeconds < 0.9 * (viewSeconds + 0.1)) then best = "engine" end
  if best == "main" then return "main" end

  job.method = best
  setStatus("check", okView and "view" or "")
  local answer
  waitUntil(function()
    answer = (readText(job.dir .. "method.txt") or ""):match("^(%a+);")
    return answer == "view" or answer == "main" or answer == "engine"
  end, 60)
  return answer or best
end

---------------------------------------------------------------- render loops

local lastStatus = 0
local function imageDone(i)
  job.done = i + 1
  if now() - lastStatus > 0.25 then
    lastStatus = now()
    setStatus("render")
  end
end

local function encoderIsBehind(i)
  return i >= job.maxPending and FS:fileExists(framePath(i - job.maxPending))
end

-- Fast: the replay never stops, every rendered frame is one video frame (or one of
-- "substeps"). The position read in onUpdate belongs to the picture that gets rendered
-- right after it, so the view always shows the position of the previous onUpdate. The
-- game works on the next picture while the finished one gets saved.
local function renderContinuous(base)
  local step = 1 / job.fps / job.substeps
  local visible, current = 0, nil -- sub frames: in the view now / rendered next
  local nextStep = 1
  local late = false              -- the game takes over a new speed one frame late
  local errorNow, errorLate, samples = 0, 0, 0
  local worst, extra, idle, waits = 0, 0, 0, 0
  local timeSave, t0, failed = 0, now(), 0

  local function save()
    if not visible or visible % job.substeps ~= 0 then return nil end
    local i = math.floor(visible / job.substeps)
    visible = nil
    if i >= job.total then return nil end
    local s0 = now()
    -- the view still shows this image, so it can be saved again; a file that stays
    -- broken is found by the program and taken again at the end
    local ok
    for attempt = 1, 3 do
      ok = view:saveToDisk(framePath(i))
      if ok then break end
      out("image %d could not be saved, attempt %d", i, attempt)
    end
    failed = ok and 0 or failed + 1
    if failed >= MAX_FAILED then error("images can not be saved any more") end
    timeSave = timeSave + now() - s0
    imageDone(i)
    return i
  end

  -- the old speed must not be active any more when the replay starts to move
  local speed = speedFor(step)
  local speedBefore = speed
  core_replay.setSpeed(speed)
  waitFrames(2)

  while true do
    local saved = save()
    if saved and (saved + 1 >= job.total or stopReason == "stop") then break end
    if saved and encoderIsBehind(saved) then
      -- stand still until there is room again; the next picture stays in the view
      waits = waits + 1
      speed = 0.0001
      core_replay.setSpeed(speed)
      waitFrames(1)
      core_replay.pause(true)
      while encoderIsBehind(saved) and not stopReason do waitFrames(3) end
    end
    visible = current

    -- plan the movement up to the next onUpdate
    local p, dt = position(), dtLast
    local target = base + nextStep * step
    local ahead = target - p
    -- the movement that is already on its way belongs to this step, plan the one after it
    if late then ahead = target + step - (p + dt * speed) end
    speedBefore, speed = speed, speedFor(ahead)
    core_replay.setSpeed(speed)
    if core_replay.state.paused then core_replay.pause(false) end
    coroutine.yield()
    if not inPlayback() then
      save()
      out("replay was closed or ended")
      break
    end

    local moved = position() - p
    current = nil
    if moved == 0 then
      idle = idle + 1
      if p >= job.length - 0.1 or idle > 60 then
        save()
        out("end of the replay at %.3f", p)
        break
      end
    else
      idle = 0
      if samples < 20 then
        samples = samples + 1
        errorNow = errorNow + math.abs(moved - dt * speed)
        errorLate = errorLate + math.abs(moved - dt * speedBefore)
        if samples == 20 and errorLate < 0.2 * errorNow then
          late = true
          out("the game applies speed changes one frame late, compensating")
        end
      end
      local deviation = position() - target
      if deviation >= -math.max(TIME_TOLERANCE, step * 0.1) then
        current = nextStep
        nextStep = nextStep + 1
        worst = math.max(worst, math.abs(deviation))
        if current <= 20 then out("step %d target=%.5f position=%.5f dt=%.4f", current, target, position(), dt) end
      else
        extra = extra + 1 -- not there yet: this frame does not become an image
      end
    end
  end
  local seconds = now() - t0
  out("%d images in %.1f s = %.2f per second; saving took %.1f s; extra frames %d; waited for encoder %d times",
    job.done, seconds, job.done / math.max(seconds, 0.001), timeSave, extra, waits)
  out("largest time error %.2f ms", worst * 1000)
end

-- Parallel: the replay stands still until the engine has taken the picture, saving goes
-- on in the background. The program decides how many images may be saved at once.
local function renderParallel(base)
  local waiting = {}   -- image -> id, in the order of the video
  local first = 0      -- oldest image that is not finished
  local worst, exact, t0 = 0, false, now()
  local lastLog, lastDone = now(), 0
  local waited, taking, most = 0, 0, 0
  local step = 1 / job.fps / job.substeps
  local failed = 0
  local fast, confirmed, tries, compare, nextCompare = false, 0, 0, nil, 5

  local function collect()
    while waiting[first] and (waiting[first] == -1 or shots.saved[waiting[first]]) do
      local id = waiting[first]
      if id == -1 or shots.saved[id].result ~= 0 then
        -- the program notices the missing file and asks for this image at the end
        failed = failed + 1
        out("image %d could not be saved", first)
        if failed >= MAX_FAILED then error("images can not be saved any more") end
      else
        failed = 0
      end
      if compare == first then
        FS:copyFile(framePath(first - 1), job.dir .. "compare_before." .. job.format)
        FS:copyFile(framePath(first), job.dir .. "compare_now." .. job.format)
        writeText(job.dir .. "compare.txt", first .. ";")
      end
      shots.saved[id], shots.taken[id], shots.own[id], waiting[first] = nil, nil, nil, nil
      imageDone(first)
      first = first + 1
    end
  end

  local function moveTo(target)
    if exact then return advanceTo(target) end
    local idle = 0
    while target - position() > math.max(TIME_TOLERANCE, step * 0.1) do
      if not inPlayback() then return false end
      local p = position()
      core_replay.setSpeed(speedFor(target - p))
      if core_replay.state.paused then core_replay.pause(false) end
      coroutine.yield()
      idle = position() == p and idle + 1 or 0
      if idle > 0 and p >= job.length - 0.1 or idle > 60 then return false end
    end
    -- nearly standing still; a real pause would take several frames
    core_replay.setSpeed(0.0001)
    -- The next rendered picture should show this moment already. Whether the engine really
    -- takes that one is tested with a few images, see "compare"; waiting is always right.
    if fast then return inPlayback() end
    if compare == "next" then
      compare = nil
      local id = takeShot(job.dir .. "compare_fast", job.factor, job.jpg)
      if id then
        waitUntil(function() return shots.saved[id] end, 60)
        if shots.saved[id] and shots.saved[id].result == 0 then compare = "taken" end
        shots.saved[id], shots.taken[id] = nil, nil
      end
    end
    coroutine.yield() -- the camera and all effects have now reached this moment
    if position() - target > math.max(0.004, step * 0.25) then
      out("the replay does not stop at once, using pauses instead")
      exact = true
      hold()
    end
    return inPlayback()
  end

  for i = 0, job.total - 1 do
    if stopReason == "stop" then break end
    local alive = true
    if type(compare) == "number" then
      local n, answer = (readText(job.dir .. "fast.txt") or ""):match("^(%d+);(%a+);")
      if tonumber(n) == compare then
        compare = nil
        confirmed = answer == "yes" and confirmed + 1 or confirmed
        if answer == "no" then tries = 99 end
        fast = confirmed >= 2
        out("image %s taken at once: %s%s", n, answer, fast and ", no more waiting" or "")
      end
    elseif not fast and not exact and tries < 8 and i >= nextCompare and job.substeps == 1 then
      tries = tries + 1
      compare, nextCompare = "next", i + 9
    end
    if i > 0 then
      for k = 1, job.substeps do
        alive = alive and moveTo(base + (i - 1 + k / job.substeps) / job.fps)
      end
    end
    if not alive then out("end of the replay at %.3f", position()) break end
    local t = now()
    if shots.inFlight >= job.limit or encoderIsBehind(i) then
      core_replay.pause(true)
      while (shots.inFlight >= job.limit or encoderIsBehind(i)) and stopReason ~= "stop" do
        coroutine.yield()
        collect()
        if now() - t > 180 then error("saving takes too long") end
      end
    end
    waited = waited + now() - t
    worst = math.max(worst, math.abs(position() - (base + i / job.fps)))
    t = now()
    waiting[i] = takeShotAgain(framePath(i):gsub("%.%w+$", ""), job.factor, job.jpg) or -1
    if compare == "taken" then compare = i end
    taking = taking + now() - t
    most = math.max(most, shots.inFlight)
    collect()
    if now() - lastLog > 15 then
      out("image %d: %.2f per second, %d at once, %d still saving", i, (job.done - lastDone) / (now() - lastLog),
        job.limit, shots.inFlight)
      lastLog, lastDone = now(), job.done
    end
  end
  waitUntil(function() collect() return shots.inFlight <= 0 end, 90)
  local seconds = now() - t0
  out("%d images in %.1f s = %.2f per second; taking %.1f s; waited for saving %.1f s; most at once %d", job.done, seconds,
    job.done / math.max(seconds, 0.001), taking, waited, most)
  out("largest time error %.2f ms", worst * 1000)
end

-- Fallback with the normal screenshot: stop for every image.
local function renderStepwise(base)
  local worst, failed = 0, 0
  for i = 0, job.total - 1 do
    local target = base + i / job.fps
    if stopReason == "stop" or not advanceTo(target) then break end
    worst = math.max(worst, math.abs(position() - target))
    waitFrames(2)
    failed = captureMain(framePath(i)) and 0 or failed + 1
    if failed >= MAX_FAILED then error("images can not be saved any more") end
    imageDone(i)
    while encoderIsBehind(i) and not stopReason do waitFrames(5) end
  end
  out("largest time error %.2f ms", worst * 1000)
end

---------------------------------------------------------------- after the last image

-- Jumping is coarse and smoke, lights and the camera start anew. So start a good second
-- earlier and let the replay run in small steps.
local function approach(target)
  if position() > target - 0.01 or target - position() > 3 then
    for _, before in ipairs({1.5, 2.5, 4, 6}) do
      core_replay.seek(math.max(0, target - before) / job.length)
      waitFrames(3)
      hold()
      if position() <= target - 1 or target - before <= 0 then break end
    end
  end
  local idle = 0
  while target - position() > 1 / 20 do
    if not inPlayback() then return false end
    local p = position()
    core_replay.setSpeed(speedFor(math.min(1 / 30, target - p - 1 / 60)))
    if core_replay.state.paused then core_replay.pause(false) end
    coroutine.yield()
    idle = position() == p and idle + 1 or 0
    if idle > 60 then return false end
  end
  hold()
  return advanceTo(target) and math.abs(position() - target) < 0.004
end

local function retake(i, target)
  if not approach(target) then
    out("image %d: %.4f is out of reach, position %.4f", i, target, position())
    return
  end
  local path = framePath(i)
  FS:removeFile(path)
  waitFrames(4) -- the picture settles
  if job.method == "view" then
    view:saveToDisk(path)
  elseif job.method == "engine" then
    local id = takeShotAgain(path:gsub("%.%w+$", ""), job.factor, job.jpg)
    if id then waitUntil(function() return shots.saved[id] end, 60) end
  else
    captureMain(path)
  end
  out("image %d taken again at %.5f, wanted %.5f", i, position(), target)
end

-- The program looks at every image and asks for broken ones. This happens after the
-- recording, because jumping back in between would be visible in the following images.
local function verify(base)
  local round, detail, lastLook = 0, "", 0
  core_replay.pause(true)
  setStatus("verify")
  while not FS:fileExists(job.dir .. "checked.txt") do
    if now() - lastLook > 0.2 then
      lastLook = now()
      local number, list = (readText(job.dir .. "retake.txt") or ""):match("^round=(%d+);images=([%d ]*);end")
      if number and tonumber(number) > round then
        round = tonumber(number)
        for image in list:gmatch("%d+") do
          if not inPlayback() then out("the replay is closed, nothing can be taken again") break end
          beat("verify", "")
          local ok, err = pcall(retake, tonumber(image), base + tonumber(image) / job.fps)
          if not ok then out("image %s: %s", image, tostring(err)) end
        end
        detail = "round " .. round
        setStatus("verify", detail)
      end
      beat("verify", detail)
    end
    coroutine.yield()
  end
end

-- Runs the replay once in normal speed while the program records what the game plays.
-- The clock of the game is written down together with the position, so both can be joined.
local function playSound(base)
  local function skipped() return FS:fileExists(job.dir .. "sound_skip.txt") end
  destroyView()
  unhookCamera()
  unhookShots()
  if snapshot then restoreSettings() end -- normal graphics, or the replay would stutter
  local t0 = now()
  while now() - t0 < 4 do beat("sound", "prepare") coroutine.yield() end
  core_replay.seek(math.max(0, base - 1.5) / job.length)
  waitFrames(5)
  hold()
  setStatus("sound", "ready")
  while not FS:fileExists(job.dir .. "sound_go.txt") do
    if skipped() then return end
    beat("sound", "ready")
    coroutine.yield()
  end

  local function showClock(seconds)
    local begin = now()
    while now() - begin < seconds do
      writeText(job.dir .. "sound_clock.txt", string.format("%.4f;", now()))
      coroutine.yield()
    end
  end
  showClock(1.5)
  local lines, ending, idle = {}, base + job.done / job.fps + 0.3, 0
  core_replay.setSpeed(1)
  core_replay.pause(false)
  while inPlayback() and position() < ending and idle < 100 do
    local p = position()
    coroutine.yield()
    if skipped() then return end
    idle = position() == p and idle + 1 or 0
    if idle == 0 then lines[#lines + 1] = string.format("%.4f %.5f", now(), position() - base) end
    beat("sound", string.format("play %.0f", math.max(0, position() - base)))
  end
  core_replay.pause(true)
  showClock(0.5)
  writeText(job.dir .. "sound_log.txt", table.concat(lines, "\n") .. "\nend")
  out("sound: replay from %.3f to %.3f, %d positions", base + (tonumber((lines[1] or ""):match(" (%S+)")) or 0), position(), #lines)
end

local function render()
  openReplay()
  job.replay = core_replay.state.loadedFile
  job.length = tonumber(core_replay.state.totalSeconds) or 0
  if job.length <= 0.5 then error("replay length unknown") end
  out("start %s length=%.3f fps=%g size=%dx%d substeps=%d start=%s", tostring(job.replay), job.length, job.fps,
    job.width, job.height, job.substeps, tostring(job.start))
  setStatus("prepare")
  saveSettings()
  setUiHidden(true)
  if raiseQuality() then
    -- shaders and textures get loaded again
    local t0 = now()
    while now() - t0 < 4 do coroutine.yield() end
  end
  hookCamera()
  goToStart()

  local base = position()
  local length = job.length - base
  if job.maxSeconds > 0 then length = math.min(length, job.maxSeconds) end
  job.total = math.max(1, math.floor(length * job.fps + 1e-6))
  out("first position %.4f, up to %d images", base, job.total)

  job.method = chooseMethod()
  if job.method ~= "view" then destroyView() end
  if job.method ~= "engine" then
    unhookShots()
    job.format, job.jpg = "png", false
  end
  out("method %s, format %s", job.method, job.format)
  if cameraHook then cameraHook.fixed, cameraHook.last = nil, position() end
  setStatus("render")
  if job.method == "engine" then renderParallel(base)
  elseif job.method == "main" then renderStepwise(base)
  else renderContinuous(base) end
  verify(base)
  if job.sound and job.done > 0 then
    local ok, err = pcall(playSound, base)
    if not ok then out("sound: %s", tostring(err)) end
  end
end

local function cleanup()
  destroyView()
  unhookCamera()
  unhookShots()
  setUiHidden(false)
  if snapshot then pcall(restoreSettings) end
end

local function finish(state, detail)
  if cameraHook and cameraHook.error then out("view error: %s", tostring(cameraHook.error)) end
  runner = nil
  pcall(core_replay.pause, true)
  pcall(core_replay.setSpeed, 1)
  cleanup()
  if fileHook then out("file events kept away from other mods: %d", fileHook.ignored) end
  out("%s %s", state, tostring(detail or ""))
  setStatus(state, detail)
  job.finished = true
end

---------------------------------------------------------------- connection to the program

local function writeGameState()
  local s = core_replay.state or {}
  local text = string.format("version=%d;state=%s;position=%.1f;total=%.1f;paused=%s;camera=%s;replay=%s;end", VERSION,
    clean(s.state or "inactive"), tonumber(s.positionSeconds) or 0, tonumber(s.totalSeconds) or 0,
    tostring(s.paused == true), clean(activeCamera()), clean(s.loadedFile))
  if text ~= lastGameText or not FS:fileExists(GAME_FILE) then
    writeText(GAME_FILE, text)
    lastGameText = text
  end
end

local function poll()
  -- the old diagnostic mod would start its own test as soon as a replay plays
  if rawget(_G, "videoRekorderDiag") then pcall(extensions.unload, "videoRekorderDiag") end

  if not restoreChecked and now() - loadedAt > 3 then
    -- the game stopped in the middle of the last job
    restoreChecked = true
    if not runner and FS:fileExists(RESTORE_FILE) then pcall(restoreSettings) end
  end

  local text = readText(HEARTBEAT_FILE)
  if text ~= heartbeat.text then heartbeat.text, heartbeat.seen = text, now() end
  local alive = text ~= nil and text ~= "" and now() - heartbeat.seen < HEARTBEAT_TIMEOUT

  if runner then
    if not alive then stopReason = "helper program is gone" end
    if FS:fileExists(job.dir .. "stop.txt") then stopReason = "stop" end
    local limit = tonumber((readText(job.dir .. "parallel.txt") or ""):match("^(%d+);"))
    if limit and limit ~= job.limit then job.limit = math.max(1, math.min(16, limit)) end
    return
  end
  if not alive then
    job = nil
    unhookFileEvents()
    return
  end
  hookFileEvents()
  if not infoWritten or not FS:fileExists(ROOT .. "info.txt") then
    infoWritten = true
    writeInfo()
  end
  writeGameState()

  local new = parseJob(readText(JOB_FILE) or "")
  if new and (not job or job.id ~= new.id) then
    job = new
    local old = readText(new.dir .. "status.txt") or ""
    if old ~= "" then
      job.finished = true -- handled before a reload of the Lua scripts
    elseif not inPlayback() and (new.replayFile or "") == "" then
      setStatus("error", "no replay is open")
      job.finished = true
    else
      stopReason, lastStatus = nil, 0
      job.done, job.total = 0, 0
      runner = coroutine.create(render)
    end
  end
end

function M.onUpdate(dtReal)
  dtLast = tonumber(dtReal) or dtLast
  if now() - lastPoll > 0.3 then
    lastPoll = now()
    poll()
  end
  if not runner then return end
  if stopReason and stopReason ~= "stop" then return finish("error", stopReason) end
  if stopReason == "stop" and job.state ~= "render" and job.state ~= "verify" and job.state ~= "sound" then return finish("done", "stopped") end
  local ok, err = coroutine.resume(runner)
  if not ok then return finish("error", err) end
  if coroutine.status(runner) == "dead" then finish("done") end
end

-- never leave the player without UI or with changed settings
function M.onExtensionUnloaded()
  cleanup()
  unhookFileEvents()
end

return M
