-- Let long Python signatures wrap at argument boundaries in LaTeX.
function Code(el)
  if FORMAT ~= "latex" or not el.text:find(", ") then return end
  local result = pandoc.List()
  for part in (el.text .. ", "):gmatch("(.-), ") do
    if #result > 0 then
      result:insert(pandoc.Code(","))
      result:insert(pandoc.Space())
    end
    result:insert(pandoc.Code(part, el.attr))
  end
  return result
end
