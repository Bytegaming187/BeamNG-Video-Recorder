-- Minimal stand-in for BeamNG. It only checks the logic of the diagnostic mod and
-- proves NOTHING about the real API.
-- Usage: lua fake_game.lua <extension.lua> <existing temp dir> <scenario>
local extPath, tmp, scenario = arg[1], arg[2], arg[3]
local realOpen = io.open
local disk = {}
local logText, csvText = {}, {}

local function real(p) return tmp .. "/" .. p:gsub("^/", ""):gsub("[/\\]", "__") end
io.open = function(p, mode)
  if scenario == "noio" then return nil, "denied" end
  if mode ~= "r" and mode ~= "rb" then disk[p] = true end
  return realOpen(real(p), mode)
end
function writeFile(p, s)
  disk[p] = true
  local f = realOpen(real(p), "w") f:write(s) f:close()
end
function readFile(p)
  if p == "/lua/ge/extensions/core/replay.lua" then return "local x\ncore_replay.seek(1) -- 100%\n" end
  local f = realOpen(real(p), "rb") if not f then return end
  local s = f:read("*a") f:close() return s
end
function log(_, _, m) logText[#logText + 1] = m end
function vec3(x, y, z) return {x = x, y = y, z = z} end

FS = {}
function FS:getUserPath() return "C:/fake/" end
function FS:getFileRealPath(p) return "C:/fake" .. p end
function FS:directoryCreate() return true end
function FS:findFiles(dir, pattern)
  if dir == "/lua/" then return {"/lua/ge/extensions/core/replay.lua"} end
  if dir == "/ui/" then return {} end
  local res, prefix = {}, dir .. pattern:gsub("%*", "")
  for p in pairs(disk) do if p:sub(1, #prefix) == prefix then res[#res + 1] = p end end
  return res
end

local total, pos, speed, paused, state = 20, 0, 1, false, "inactive"
local pendingPng = {}
be = {}
function be:getPlayerVehicle()
  return {getPosition = function() return {x = pos * 10, y = 0, z = 0} end}
end
core_replay = {
  state = {},
  pause = function(v) paused = v end,
  setSpeed = function(v) speed = v end,
  seek = function(v)
    if scenario == "seconds" then pos = v else pos = v * total end
    pos = math.max(0, math.min(total, pos))
  end,
  jumpFrames = function(n) pos = pos + n / 30 end,
}
if scenario == "noreplay" then core_replay = nil end
if scenario == "noseek" then core_replay.seek = nil end
if scenario ~= "nocapture" then
  function createScreenshot(base, fmt)
    pendingPng[#pendingPng + 1] = {path = base .. "." .. fmt, frames = 4}
  end
end
core_camera = {getPosition = function() end, getQuat = function() end, getFovDeg = function() return 60 end}
render_renderViews = {takeScreenshot = function() error("bad options") end}
ui_imgui = {
  Begin = function() end, End = function() end, TextUnformatted = function() end,
  Button = function() return false end,
}
if scenario == "noimgui" then ui_imgui = nil end
-- like strict environments: reading an undefined global raises an error
setmetatable(_G, {__index = function(_, k) error("undefined global " .. tostring(k), 2) end})

local M = assert(loadfile(extPath))()
M.onExtensionLoaded()
local dt = 1 / 50
for i = 1, 30000 do
  if i == 30 then state = "playback" end
  if scenario == "closed" and i == 600 then state = "inactive" end
  if state == "playback" and not paused then pos = math.min(total, pos + dt * speed) end
  for _, p in ipairs(pendingPng) do
    p.frames = p.frames - 1
    if p.frames == 0 then
      local f = realOpen(real(p.path), "wb")
      f:write("\137PNG\r\n\26\n\0\0\0\13IHDR\0\0\10\0\0\0\5\160" .. ("x"):rep(50) .. "\0\0\0\0IEND\174\66\96\130")
      f:close()
      disk[p.path] = true
    end
  end
  M.onReplayStateChanged({state = state, positionSeconds = pos, totalSeconds = total, speed = speed, paused = paused})
  M.onUpdate(dt, paused and 0 or dt, dt)
end
io.stdout:write(table.concat(logText, "\n"), "\n")
