-- Atomic fenced HSET — rejects writes with stale fence tokens.
-- KEYS[1] = lease key (e.g. session:lease:{scope}:{resource_id})
-- KEYS[2] = target hash key to write fields into
-- ARGV[1] = presented fence token
-- ARGV[2..N] = field/value pairs (even count)
--
-- Returns: {1, presented_token} on success
--          {0, current_token}   on stale token (presented < current)

local fence_key = KEYS[1] .. ':fence'
local current = tonumber(redis.call('GET', fence_key))
local presented = tonumber(ARGV[1])

if current == nil or presented < current then
    return {0, current or -1}
end

for i = 2, #ARGV, 2 do
    redis.call('HSET', KEYS[2], ARGV[i], ARGV[i + 1])
end
return {1, presented}
