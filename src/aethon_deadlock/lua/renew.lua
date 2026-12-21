-- Atomic lease renewal: only the holder can extend TTL.
-- KEYS[1] = lease key (e.g. session:lease:{scope}:{resource_id})
-- ARGV[1] = owner identifier
-- ARGV[2] = new TTL in seconds
--
-- Returns: 1 on success (renewed)
--          0 if not held by this owner
--         -1 if lease expired (key absent)

local key = KEYS[1]
local owner = ARGV[1]
local ttl = tonumber(ARGV[2])

local current = redis.call('GET', key)
if current == false then
    return -1
elseif current == owner then
    redis.call('EXPIRE', key, ttl)
    return 1
else
    return 0
end
