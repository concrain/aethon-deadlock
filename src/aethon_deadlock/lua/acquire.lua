-- Atomic lease acquisition with re-entrant support.
-- KEYS[1] = lease key (e.g. session:lease:{scope}:{resource_id})
-- ARGV[1] = owner identifier
-- ARGV[2] = TTL in seconds
--
-- Returns: {1, owner, ttl, fence_token}      on success (acquired or re-acquired)
--          {0, current_owner, ttl_remaining} on denial (different owner holds it)

local key = KEYS[1]
local owner = ARGV[1]
local ttl = tonumber(ARGV[2])

local fence_key = key .. ':fence'

local current = redis.call('GET', key)
if current == false then
    redis.call('SET', key, owner, 'EX', ttl)
    local token = redis.call('INCR', fence_key)
    return {1, owner, ttl, token}
elseif current == owner then
    -- Re-entrant: same owner refreshes TTL (idempotent renewal)
    redis.call('EXPIRE', key, ttl)
    local token = redis.call('INCR', fence_key)
    return {1, owner, ttl, token}
else
    local remaining = redis.call('TTL', key)
    return {0, current, remaining}
end
