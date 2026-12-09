-- Pandoc Lua filter: keep only the section named in $PANGRAM_SECTION.
-- Matches a heading by its number ("3", "3.2", "A.1"), its exact title, or a
-- title prefix, and keeps everything up to the next heading of the same or a
-- higher level. Errors with the list of headings when nothing matches.
local query = os.getenv("PANGRAM_SECTION")

local function squeeze(s)
  return (s:gsub("%s+", " "):gsub("^ ", ""):gsub(" $", ""))
end

local function split_num(title)
  local num, name = title:match("^(%S+)%s+(.+)$")
  if num and (num:match("^%d+[%.%d]*%.?$") or num:match("^%u[%.%d]*%.?$")) then
    return (num:gsub("%.$", "")), name
  end
  return nil, title
end

local function score(q, title)
  title = squeeze(title)
  local num, name = split_num(title)
  local lq, lname, lfull = q:lower(), name:lower(), title:lower()
  if num and num:lower() == lq then return 3 end
  if lname == lq or lfull == lq then return 2 end
  if lname:sub(1, #lq) == lq and not lname:sub(#lq + 1, #lq + 1):match("%w") then return 1 end
  return 0
end

function Pandoc(doc)
  if not query or query == "" then return doc end
  local q = squeeze(query):gsub("%.$", "")
  local best_i, best_level, best_s, seen = nil, nil, 0, {}
  for i, b in ipairs(doc.blocks) do
    if b.t == "Header" then
      local title = pandoc.utils.stringify(b)
      table.insert(seen, string.rep("  ", b.level - 1) .. title)
      local s = score(q, title)
      if s > best_s then best_s, best_i, best_level = s, i, b.level end
    end
  end
  if not best_i then
    error("section not found: " .. query .. "\nheadings in this document:\n" .. table.concat(seen, "\n"))
  end
  local out = {}
  for i = best_i, #doc.blocks do
    local b = doc.blocks[i]
    if i > best_i and b.t == "Header" and b.level <= best_level then break end
    table.insert(out, b)
  end
  return pandoc.Pandoc(out, doc.meta)
end
