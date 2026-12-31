-- Phase 0 diagnostic: finds out which replay/screenshot API this BeamNG build has
-- and measures whether a replay can be stepped frame by frame.
-- Function names used here are CANDIDATES. Everything is existence-checked and
-- wrapped in pcall; the results decide what the real mod may rely on.
local M = {}

local TAG = "videoRekorderDiag"
local ROOT = "/videoRekorderDiag/"
local FPS = 60
local WIDTH, HEIGHT = 2560, 1440
local SERIES_LENGTH = 10
local AUTO_START_SECONDS = 5

local outDir
local logBuffer, logPending = {}, {}
local csv = {}
local frame, clock = 0, 0
local lastDt = {0, 0, 0}
local hookState = {}
local jobs = {}
local status = "Startet"
local hideWindow = false
local imguiBroken = false
local autoTimer, autoDone = 0, false
local testRunning = false
local seekMode -- "fraction" or "seconds"

---------------------------------------------------------------- output

local function writeText(path, text, mode)
  local ok, f = pcall(io.open, path, mode or "w")
  if ok and f then
    f:write(text)
    f:close()
    return true
  end
  return false
end

local function flush()
  if not outDir or #logPending == 0 then return end
  local text = table.concat(logPending, "\n") .. "\n"
  if not writeText(outDir .. "report.txt", text, "a") and type(rawget(_G, "writeFile")) == "function" then
    pcall(writeFile, outDir .. "report.txt", table.concat(logBuffer, "\n") .. "\n")
  end
  logPending = {}
end

local function out(fmt, ...)
  local msg = select("#", ...) > 0 and string.format(fmt, ...) or fmt
  local line = string.format("[%7d %9.3f] %s", frame, clock, msg)
  logBuffer[#logBuffer + 1] = line
  logPending[#logPending + 1] = line
  if type(rawget(_G, "log")) == "function" then pcall(log, "I", TAG, msg) end
end

local function str(v)
  if type(v) == "number" then return string.format("%.6f", v) end
  local ok, s = pcall(tostring, v)
  return ok and s or "<?>"
end

local function dumpFlat(t)
  if type(t) ~= "table" then return str(t) end
  local parts = {}
  for k, v in pairs(t) do parts[#parts + 1] = str(k) .. "=" .. str(v) end
  table.sort(parts)
  return "{" .. table.concat(parts, ", ") .. "}"
end

local function listMembers(name, obj)
  if obj == nil then out("MEMBERS %s: nil", name) return end
  local names, seen = {}, {}
  local function collect(t)
    if type(t) ~= "table" then return end
    pcall(function()
      for k, v in pairs(t) do
        if not seen[k] then
          seen[k] = true
          names[#names + 1] = str(k) .. ":" .. type(v)
        end
      end
    end)
  end
  collect(obj)
  local ok, mt = pcall(getmetatable, obj)
  if ok and type(mt) == "table" then
    collect(mt)
    collect(rawget(mt, "__index"))
  end
  table.sort(names)
  out("MEMBERS %s (%s): %s", name, type(obj), table.concat(names, " "))
end

-- Calls fn, logs the outcome, returns ok plus the first result.
local function try(label, fn, ...)
  local ok, a, b, c = pcall(fn, ...)
  if ok then
    out("CALL %s -> ok %s %s %s", label, str(a), str(b), str(c))
  else
    out("CALL %s -> ERROR %s", label, str(a))
  end
  return ok, a
end

local function has(tbl, name)
  if type(tbl) ~= "table" then return false end
  local ok, v = pcall(function() return tbl[name] end)
  return ok and type(v) == "function"
end

-- Undefined globals may raise an error, and others are created lazily.
local function global(name)
  local ok, v = pcall(function() return _G[name] end)
  return ok and v or nil
end

-- Looking up extensions[name] makes the game load it, so only do that for modules
-- that are known to be passive.
local LOADABLE = {core_replay = true, core_camera = true, screenshot = true, render_renderViews = true}

local function ext(name)
  local v = global(name)
  if type(v) == "table" then return v end
  if LOADABLE[name] then
    local ok, e = pcall(function() return extensions[name] end)
    if ok and type(e) == "table" then return e end
  end
end

---------------------------------------------------------------- coroutine helpers

local function waitFrames(n)
  for _ = 1, n do coroutine.yield() end
end

local function waitUntil(fn, maxFrames, maxSeconds)
  local f0, t0 = frame, clock
  while true do
    local r = fn()
    if r then return r, frame - f0, clock - t0 end
    if frame - f0 >= maxFrames or clock - t0 >= maxSeconds then
      return nil, frame - f0, clock - t0
    end
    coroutine.yield()
  end
end

---------------------------------------------------------------- discovery

local SOURCE_NAME_PATTERNS = {
  "replay", "screenshot", "renderview", "thumbnail", "simtime", "core/paths%.lua",
  "photomode", "cinematic", "core/camera%.lua",
}
local GREP_TERMS = {
  "createScreenshot", "takeScreenshot", "core_replay", "getFileStream", "jumpFrames",
  "setFixedTimestep", "FixedDelta", "timeScale", "ScreenshotFormat", "getColorBuffer",
  "onReplayStateChanged", "io.popen", "os.execute",
}

local function findFiles(dir, pattern, depth)
  local ok, files = pcall(function() return FS:findFiles(dir, pattern, depth, true, false) end)
  if ok and type(files) == "table" then return files end
  return {}, ok and "no table" or str(files)
end

local function readText(path)
  if type(rawget(_G, "readFile")) == "function" then
    local ok, s = pcall(readFile, path)
    if ok and type(s) == "string" then return s end
  end
  local ok, f = pcall(io.open, path, "r")
  if ok and f then
    local s = f:read("*a")
    f:close()
    return s
  end
end

local function copySource(path, content)
  local flat = path:gsub("^/", ""):gsub("[/\\:]", "__")
  if not writeText(outDir .. "gamesrc__" .. flat .. ".txt", content) then
    out("COPY failed %s", path)
  end
end

local function scanSources()
  status = "Liest Spiel-Schnittstellen"
  local files, err = findFiles("/lua/", "*.lua", -1)
  out("SCAN lua files: %d %s", #files, err or "")
  local hits, copied = 0, 0
  for i, path in ipairs(files) do
    local lower = path:lower()
    if not lower:find("videorekorder", 1, true) then
      local content = readText(path)
      if content then
        for _, p in ipairs(SOURCE_NAME_PATTERNS) do
          if lower:find(p) then
            copySource(path, content)
            copied = copied + 1
            break
          end
        end
        local wanted = {}
        for _, term in ipairs(GREP_TERMS) do
          if content:find(term, 1, true) then wanted[#wanted + 1] = term end
        end
        if #wanted > 0 and hits < 1500 then
          local n = 0
          for line in (content .. "\n"):gmatch("(.-)\r?\n") do
            n = n + 1
            for _, term in ipairs(wanted) do
              if line:find(term, 1, true) then
                hits = hits + 1
                out("GREP %s:%d: %s", path, n, line:gsub("^%s+", ""):sub(1, 220))
                break
              end
            end
          end
        end
      end
    end
    if i % 15 == 0 then coroutine.yield() end
  end
  out("SCAN done: %d hits, %d files copied", hits, copied)

  for _, path in ipairs((findFiles("/ui/", "*eplay*", -1))) do
    if path:find("%.js$") or path:find("%.vue$") or path:find("%.html$") then
      local content = readText(path)
      if content and #content < 500000 then copySource(path, content) end
    end
  end
end

local function discover()
  for _, name in ipairs({"beamng_version", "beamng_versionb", "beamng_buildinfo", "beamng_arch", "_VERSION"}) do
    out("INFO %s = %s", name, str(global(name)))
  end
  pcall(function() out("INFO user path = %s", str(FS:getUserPath())) end)
  pcall(function() out("INFO real output path = %s", str(FS:getFileRealPath(outDir))) end)
  pcall(function() out("INFO jit = %s", str(global("jit") and jit.version)) end)
  out("INFO io.popen=%s os.execute=%s", type(io.popen), type(os.execute))

  for _, name in ipairs({
    "core_replay", "screenshot", "render_renderViews", "simTimeAuthority",
    "core_camera", "core_paths", "core_settings_graphic", "Engine", "settings", "photoMode",
  }) do
    listMembers(name, ext(name) or global(name))
  end
  listMembers("be", global("be"))
  listMembers("FS", global("FS"))
  local ok, stream = pcall(function() return be:getFileStream() end)
  listMembers("be:getFileStream()", ok and stream or nil)

  local globals = {}
  for k, v in pairs(_G) do
    local l = str(k):lower()
    if l:find("screenshot") or l:find("replay") or l:find("timescale") or l:find("render")
      or l:find("timestep") or l:find("simtime") or l:find("capture") then
      globals[#globals + 1] = str(k) .. ":" .. type(v)
    end
  end
  table.sort(globals)
  out("GLOBALS %s", table.concat(globals, " "))
  coroutine.yield()
  scanSources()
  flush()
  status = "Bereit. Bitte ein Replay abspielen."
end

---------------------------------------------------------------- replay access

local function replayInfo()
  local r = ext("core_replay")
  local info = {}
  local function merge(t)
    if type(t) == "table" then for k, v in pairs(t) do info[k] = v end end
  end
  if r then
    merge(type(r.state) == "table" and r.state or nil)
    merge(hookState)
    if has(r, "getPositionSeconds") then
      local ok, v = pcall(r.getPositionSeconds)
      if ok and type(v) == "number" then info.positionSeconds = v end
    end
    if has(r, "getTotalSeconds") then
      local ok, v = pcall(r.getTotalSeconds)
      if ok and type(v) == "number" then info.totalSeconds = v end
    end
    if has(r, "getState") then
      local ok, v = pcall(r.getState)
      if ok and type(v) == "string" then info.state = v end
    end
  else
    merge(hookState)
  end
  return info
end

local function isPlayback()
  local i = replayInfo()
  if type(i.state) == "string" then
    return i.state == "playback" or i.state == "playing"
  end
  return (tonumber(i.totalSeconds) or 0) > 0
end

local function position() return tonumber(replayInfo().positionSeconds) end

local function vehiclePosition()
  local ok, x, y, z = pcall(function()
    local p = be:getPlayerVehicle(0):getPosition()
    return p.x, p.y, p.z
  end)
  if ok then return x, y, z end
end

local function sample(phase, index, target)
  local x, y, z = vehiclePosition()
  local function n(v) return type(v) == "number" and string.format("%.6f", v) or "" end
  csv[#csv + 1] = table.concat({
    phase, tostring(index), tostring(frame), n(clock), n(lastDt[1]), n(lastDt[2]), n(lastDt[3]),
    n(target), n(position()), n(x), n(y), n(z),
  }, ",")
end

local function setPaused(want)
  local r = ext("core_replay")
  if has(r, "pause") then try("core_replay.pause(" .. str(want) .. ")", r.pause, want) end
  waitFrames(5)
  local p = replayInfo().paused
  if type(p) == "boolean" and p ~= want and has(r, "togglePlay") then
    try("core_replay.togglePlay()", r.togglePlay)
    waitFrames(5)
  end
  out("PAUSE wanted=%s state=%s", str(want), str(replayInfo().paused))
end

local function seekTo(seconds, total)
  local arg = seekMode == "seconds" and seconds or seconds / total
  return pcall(ext("core_replay").seek, arg)
end

---------------------------------------------------------------- capture candidates

local function pngInfo(path)
  local ok, f = pcall(io.open, path, "rb")
  if not ok or not f then return nil end
  local head = f:read(24) or ""
  local size = f:seek("end") or 0
  local tail = ""
  if size > 12 then
    f:seek("set", size - 12)
    tail = f:read(12) or ""
  end
  f:close()
  local info = {size = size, png = head:sub(2, 4) == "PNG"}
  if info.png and #head == 24 then
    local function u32(i)
      local a, b, c, d = head:byte(i, i + 3)
      return ((a * 256 + b) * 256 + c) * 256 + d
    end
    info.width, info.height = u32(17), u32(21)
    info.complete = tail:find("IEND", 1, true) ~= nil
  end
  return info
end

local CAPTURE = {
  {
    name = "renderViews",
    available = function() return has(ext("render_renderViews"), "takeScreenshot") end,
    run = function(base)
      local cam = ext("core_camera")
      ext("render_renderViews").takeScreenshot({
        renderViewName = TAG,
        filename = base .. ".png",
        resolution = vec3(WIDTH, HEIGHT, 0),
        pos = cam.getPosition(),
        rot = cam.getQuat(),
        fov = cam.getFovDeg(),
        nearPlane = 0.1,
      })
    end,
  },
  {
    name = "createScreenshot",
    available = function() return type(global("createScreenshot")) == "function" end,
    run = function(base) createScreenshot(base, "png") end,
  },
  {
    name = "screenshotExtension",
    gameFolder = true, -- game picks name and folder, so not usable for the series
    available = function() return has(ext("screenshot"), "doScreenshot") end,
    run = function() ext("screenshot").doScreenshot() end,
  },
}

local function markerPath(name) return ROOT .. "attempt_" .. name .. ".txt" end

local function markerExists(name)
  local ok, f = pcall(io.open, markerPath(name), "r")
  if not ok or not f then return false end
  local s = f:read("*a")
  f:close()
  return s:find("running", 1, true) ~= nil
end

local function newFiles(dir, prefix, known)
  local result = {}
  for _, p in ipairs((findFiles(dir, prefix .. "*", -1))) do
    if not (known and known[p]) then result[#result + 1] = p end
  end
  return result
end

-- Takes one image. Returns the path once the file is complete.
local function capture(method, name)
  local dir, prefix, known = outDir, name, nil
  if method.gameFolder then
    dir, prefix, known = "/screenshots/", "", {}
    for _, p in ipairs((findFiles(dir, "*", -1))) do known[p] = true end
  end
  local ok, err = pcall(method.run, outDir .. name)
  if not ok then
    out("CAPTURE %s %s -> ERROR %s", method.name, name, str(err))
    return nil
  end
  local lastSize, stable, firstSeen = -1, 0, nil
  local path, frames, seconds = waitUntil(function()
    local found = newFiles(dir, prefix, known)[1]
    if not found then return end
    firstSeen = firstSeen or frame
    local info = pngInfo(found)
    if not info or info.size == 0 then return end
    if info.png then return info.complete and found or nil end
    stable = info.size == lastSize and stable + 1 or 0
    lastSize = info.size
    return stable >= 10 and found or nil
  end, 2000, 20)
  local info = path and pngInfo(path) or {}
  out("CAPTURE %s %s -> path=%s frames=%d seconds=%.3f firstSeenFrame=%s info=%s",
    method.name, name, str(path), frames, seconds, str(firstSeen), dumpFlat(info))
  return path
end

---------------------------------------------------------------- replay test

local function calibrateSeek(total)
  local r = ext("core_replay")
  for _, try_ in ipairs({{"fraction", 0.5, total * 0.5}, {"seconds", total * 0.5, total * 0.5}}) do
    try("core_replay.seek(" .. str(try_[2]) .. ")", r.seek, try_[2])
    local hit, frames = waitUntil(function()
      local p = position()
      return p and math.abs(p - try_[3]) < math.max(0.25, total * 0.02)
    end, 120, 5)
    out("SEEK mode=%s hit=%s frames=%d pos=%s expected=%s",
      try_[1], str(hit), frames, str(position()), str(try_[3]))
    if hit then return try_[1] end
  end
end

local function runReplayTest()
  local r = ext("core_replay")
  status = "Test: Vorbereitung"
  out("REPLAY state %s", dumpFlat(replayInfo()))
  out("REPLAY hook state %s", dumpFlat(hookState))
  if not r then error("core_replay not found") end
  local total = tonumber(replayInfo().totalSeconds) or 0
  if total < 8 then
    error("replay too short or length unknown: " .. str(total))
  end

  setPaused(true)
  local p0 = position()
  waitFrames(30)
  out("PAUSE position drift over 30 frames: %s -> %s", str(p0), str(position()))

  if has(r, "seek") then seekMode = calibrateSeek(total) else out("SEEK not available") end
  local start = math.min(total * 0.3, total - 6)
  local canSeek = seekMode ~= nil

  -- 1) exact stepping: watch how position and vehicle settle after each seek
  if canSeek then
    status = "Test: Einzelbilder ansteuern"
    for i = 0, 29 do
      local target = start + i / FPS
      local ok, err = seekTo(target, total)
      if not ok then out("SEEK step %d ERROR %s", i, str(err)) break end
      for _ = 1, 8 do
        coroutine.yield()
        sample("seekstep", i, target)
      end
    end
    -- same target from both directions must give the same picture
    for i, from in ipairs({start - 1, start + 1, start - 1, start + 1}) do
      seekTo(from, total)
      waitFrames(10)
      seekTo(start, total)
      waitFrames(10)
      sample("repeat", i, start)
    end
  end

  -- 2) stepping by recorded frames
  if has(r, "jumpFrames") then
    status = "Test: Replay-Frames"
    for i = 1, 20 do
      local ok, err = pcall(r.jumpFrames, 1)
      if not ok then out("JUMPFRAMES ERROR %s", str(err)) break end
      waitFrames(5)
      sample("jumpframes", i)
    end
  end

  -- 3) normal playback and slow motion
  for _, speed in ipairs({1, 0.125, 0.02}) do
    status = "Test: Tempo " .. speed
    if canSeek then
      seekTo(start, total)
      waitFrames(10)
    end
    if has(r, "setSpeed") then
      try("core_replay.setSpeed(" .. speed .. ")", r.setSpeed, speed)
    end
    setPaused(false)
    local t0, i = clock, 0
    while clock - t0 < 2 and i < 400 do
      coroutine.yield()
      i = i + 1
      sample("play_" .. speed, i)
    end
    out("SPEED %s state %s", str(speed), dumpFlat(replayInfo()))
    setPaused(true)
    if not has(r, "setSpeed") then break end
  end
  if has(r, "setSpeed") then pcall(r.setSpeed, 1) end
  flush()

  -- 4) single images. The marker survives a crash, so the next start skips the culprit.
  local working
  hideWindow = true
  for _, method in ipairs(CAPTURE) do
    local available = method.available()
    out("CAPTURE method %s available=%s", method.name, str(available))
    if available and markerExists(method.name) then
      out("CAPTURE method %s SKIPPED: game stopped during the previous attempt", method.name)
    elseif available then
      flush()
      writeText(markerPath(method.name), "running")
      waitFrames(3)
      local path = capture(method, "single_" .. method.name)
      waitFrames(30)
      writeText(markerPath(method.name), "finished")
      if path and not method.gameFolder and not working then working = method end
    end
  end
  out("CAPTURE usable method: %s", working and working.name or "none")

  -- 5) ten consecutive video frames, once via seek and once in slow motion
  if working and canSeek then
    for i = 0, SERIES_LENGTH - 1 do
      local target = start + i / FPS
      seekTo(target, total)
      waitFrames(8)
      sample("series_seek", i, target)
      if not capture(working, string.format("seek_%04d", i)) then break end
    end
  end
  if working and has(r, "setSpeed") then
    if canSeek then
      seekTo(start, total)
      waitFrames(10)
    end
    pcall(r.setSpeed, 0.02)
    setPaused(false)
    local base = position() or 0
    for i = 0, SERIES_LENGTH - 1 do
      local target = base + i / FPS
      if not waitUntil(function() return (position() or 0) >= target end, 3000, 20) then
        out("SLOWMO target %s not reached, pos=%s", str(target), str(position()))
        break
      end
      sample("series_slowmo", i, target)
      if not capture(working, string.format("slow_%04d", i)) then break end
      sample("series_slowmo_after", i, target)
    end
  end
end

local function replayJob()
  testRunning = true
  csv = {"phase,index,frame,clock,dtReal,dtSim,dtRaw,target,position,x,y,z"}
  -- waitFrames yields through this inner coroutine so that errors still reach the cleanup
  local co = coroutine.create(runReplayTest)
  local failure
  while coroutine.status(co) ~= "dead" do
    local ok, err = coroutine.resume(co)
    if not ok then failure = err break end
    if coroutine.status(co) ~= "dead" then
      coroutine.yield()
      if not isPlayback() then failure = "replay was closed during the test" break end
    end
  end
  local r = ext("core_replay")
  if has(r, "setSpeed") then pcall(r.setSpeed, 1) end
  if has(r, "pause") then pcall(r.pause, true) end
  hideWindow = false
  testRunning = false
  if not writeText(outDir .. "samples.csv", table.concat(csv, "\n") .. "\n")
    and type(rawget(_G, "writeFile")) == "function" then
    pcall(writeFile, outDir .. "samples.csv", table.concat(csv, "\n") .. "\n")
  end
  if failure then
    out("TEST FAILED: %s", str(failure))
    status = "Fehler: " .. str(failure)
  else
    out("TEST FINISHED")
    status = "Fertig. Das Diagnose-Programm sammelt die Ergebnisse ein."
  end
  flush()
end

---------------------------------------------------------------- game hooks

local function start()
  if testRunning then return end
  testRunning = true
  autoDone = true
  jobs[#jobs + 1] = coroutine.create(replayJob)
end

local function drawWindow()
  if imguiBroken or hideWindow then return end
  local im = global("ui_imgui")
  if type(im) ~= "table" then
    imguiBroken = true
    out("IMGUI not available")
    return
  end
  local ok, err = pcall(function()
    im.Begin("Video Rekorder Diagnose")
    local okInner, errInner = pcall(function()
      im.TextUnformatted(status)
      if not testRunning and im.Button("Test starten") then start() end
    end)
    im.End()
    if not okInner then error(errInner, 0) end
  end)
  if not ok then
    imguiBroken = true
    out("IMGUI ERROR %s", str(err))
  end
end

function M.onUpdate(dtReal, dtSim, dtRaw)
  if not outDir then return end
  frame = frame + 1
  lastDt = {dtReal, dtSim, dtRaw}
  clock = clock + (tonumber(dtReal) or 0)
  if jobs[1] then
    local ok, err = coroutine.resume(jobs[1])
    if not ok then
      out("JOB ERROR %s", str(err))
      status = "Fehler: " .. str(err)
      testRunning = false
      hideWindow = false
    end
    if coroutine.status(jobs[1]) == "dead" then table.remove(jobs, 1) end
  elseif not autoDone then
    autoTimer = isPlayback() and autoTimer + (tonumber(dtReal) or 0) or 0
    if autoTimer >= AUTO_START_SECONDS then start() end
  end
  if frame % 60 == 0 then flush() end
  drawWindow()
end

function M.onReplayStateChanged(state)
  if type(state) == "table" then
    hookState = {}
    for k, v in pairs(state) do hookState[k] = v end
  end
end

function M.onExtensionLoaded()
  outDir = ROOT .. os.date("%Y%m%d_%H%M%S") .. "/"
  pcall(function() FS:directoryCreate(outDir, true) end)
  out("DIAG version 1")
  flush()
  jobs[#jobs + 1] = coroutine.create(discover)
end

M.start = start

return M
