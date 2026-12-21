-- Atomic lease release: only the holder can release.
-- KEYS[1] = lease key (e.g. session:lease:{scope}:{resource_id})
-- ARGV[1] = owner identifier
--
-- Returns: 1 on success (released)
--          0 if not held by this owner

local key = KEYS[1]
local owner = ARGV[1]

local current = redis.call('GET', key)
if current == owner then
    redis.call('DEL', key)
    return 1
else
    return 0
end
