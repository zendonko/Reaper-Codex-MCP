-- The MCP server prepends module_path, output_path, error_path and seconds.
local function fail(message)
  local file = assert(io.open(error_path .. ".part", "w"))
  file:write(tostring(message))
  file:close()
  os.rename(error_path .. ".part", error_path)
end

reaper.gmem_attach("CodexGuitarHistoryV1")
local previous = reaper.gmem_read(3)
local started = reaper.time_precise()
local function run()
  if reaper.gmem_read(3) == previous then
    if reaper.time_precise() - started < 1 then reaper.defer(run); return end
    fail("No live audio. Enable the guitar FX and input monitoring. Check the REAPER audio device.")
    return
  end
  local ok, err = pcall(function() dofile(module_path)(output_path, seconds) end)
  if not ok then fail(err) end
end
reaper.defer(run)
