-- Remove a hold record and any wait edges involving this actor+resource.
-- KEYS[1] = session:graph:{scope}:edges  (hash: "waiter->holder" => "resource_id")
-- KEYS[2] = session:graph:{scope}:holds  (hash: "holder:resource_id" => lease_key)
-- ARGV[1] = holder actor id
-- ARGV[2] = resource_id
--
-- Returns: number of wait edges removed

local edges_key = KEYS[1]
local holds_key = KEYS[2]
local holder = ARGV[1]
local resource = ARGV[2]

-- Remove the hold record
redis.call('HDEL', holds_key, holder .. ':' .. resource)

-- Remove any wait edges where this holder is the target for this resource
local removed = 0
local all_edges = redis.call('HGETALL', edges_key)
for i = 1, #all_edges, 2 do
    local ek = all_edges[i]
    local res = all_edges[i + 1]
    if res == resource then
        local sep = string.find(ek, '->')
        if sep then
            local to = string.sub(ek, sep + 2)
            if to == holder then
                redis.call('HDEL', edges_key, ek)
                removed = removed + 1
            end
        end
    end
end

return removed
