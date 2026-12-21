-- Atomic add-wait-edge + DFS cycle detection with lease liveness validation.
-- KEYS[1] = session:graph:{scope}:edges  (hash: "waiter->holder" => "resource_id")
-- KEYS[2] = session:graph:{scope}:holds  (hash: "holder:resource_id" => lease_key)
-- ARGV[1] = waiter actor id
-- ARGV[2] = holder actor id
-- ARGV[3] = resource_id
--
-- Returns: {0}           if no cycle (edge added)
--          {1, a, b, ..} if cycle found (actors in cycle path)
--          {-1}          if holder's lease expired (edge NOT added, stale)

local edges_key = KEYS[1]
local holds_key = KEYS[2]
local waiter = ARGV[1]
local holder = ARGV[2]
local resource = ARGV[3]

-- Self-loop guard: same actor waiting on itself is stale, not a cycle
if waiter == holder then
    return {-1}
end

-- Validate holder's lease is still live
local lease_key = redis.call('HGET', holds_key, holder .. ':' .. resource)
if lease_key == false then
    return {-1}
end
local lease_val = redis.call('GET', lease_key)
if lease_val == false then
    -- Lease expired — clean up stale hold record
    redis.call('HDEL', holds_key, holder .. ':' .. resource)
    return {-1}
end

-- Add the wait edge
local edge_key = waiter .. '->' .. holder
redis.call('HSET', edges_key, edge_key, resource)

-- DFS from waiter looking for a cycle back to waiter
local visited = {}
local stack = {waiter}
local parent = {}
parent[waiter] = waiter

while #stack > 0 do
    local node = table.remove(stack)
    if visited[node] == nil then
        visited[node] = true
        -- Find all edges FROM this node
        local all_edges = redis.call('HGETALL', edges_key)
        for i = 1, #all_edges, 2 do
            local ek = all_edges[i]
            -- Parse "from->to"
            local sep = string.find(ek, '->')
            if sep then
                local from = string.sub(ek, 1, sep - 1)
                local to = string.sub(ek, sep + 2)
                if from == node then
                    if to == waiter then
                        -- Cycle found — reconstruct path
                        local path = {waiter}
                        local cur = node
                        while cur ~= waiter do
                            table.insert(path, 1, cur)
                            cur = parent[cur]
                        end
                        table.insert(path, waiter)
                        return cjson.encode({1, path})
                    end
                    if visited[to] == nil then
                        table.insert(stack, to)
                        parent[to] = node
                    end
                end
            end
        end
    end
end

return {0}
