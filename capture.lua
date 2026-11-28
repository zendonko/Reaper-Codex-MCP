-- Run via the local bridge with a unique output path for each request.
return function(path, seconds)
  reaper.gmem_attach("CodexGuitarHistoryV1")
  local read = reaper.gmem_read
  local epoch, rate, cap, finish = read(0), math.floor(read(1)), math.floor(read(2)), math.floor(read(3))
  assert(rate > 0 and cap > 0 and finish > 0, "Buffer empty. Open the guitar project and enable audio.")
  local frames = math.min(math.floor(seconds*rate), finish, cap - math.ceil(rate*2))
  assert(frames > 0, "Insufficient audio")
  local first = finish - frames
  local bytes = frames*4
  local file = assert(io.open(path..".part","wb"))
  local ok, err = pcall(function()
    assert(file:write(string.pack("<c4I4c4c4I4I2I2I4I4I2I2c4I4",
      "RIFF",36+bytes,"WAVE","fmt ",16,1,2,rate,rate*4,4,16,"data",bytes)))
    local block = {}
    for i=first,finish-1 do
      block[#block+1] = string.pack("<I4",math.floor(read(64+i%cap)))
      if #block == 4096 or i == finish-1 then
        assert(file:write(table.concat(block)))
        block = {}
      end
    end
    assert(epoch == read(0) and read(3)-first <= cap, "Audio changed during capture. Retry.")
  end)
  local closed, close_err = file:close()
  if not ok or not closed then os.remove(path..".part"); error(err or close_err) end
  assert(os.rename(path..".part",path))
end
