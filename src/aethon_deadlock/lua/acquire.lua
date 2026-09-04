-- Atomic lease acquisition with re-entrant support.
-- KEYS[1] = lease key (e.g. lease:{scope}:{resource_id})
-- ARGV[1] = owner identifier
-- ARGV[2] = TTL in seconds
--
-- Returns: {1, owner, ttl}                  on success (acquired or re-acquired)
--          {0, current_owner, ttl_remaining} on denial (different owner holds it)

local key = KEYS[1]
local owner = ARGV[1]
local ttl = tonumber(ARGV[2])

local current = redis.call('GET', key)
if current == false then
    redis.call('SET', key, owner, 'EX', ttl)
    return {1, owner, ttl}
elseif current == owner then
    -- Re-entrant: same owner refreshes TTL (idempotent renewal)
    redis.call('EXPIRE', key, ttl)
    return {1, owner, ttl}
else
    local remaining = redis.call('TTL', key)
    return {0, current, remaining}
end
