-- Record that an actor holds a resource (for lease liveness validation in DFS).
-- KEYS[1] = session:graph:{scope}:holds  (hash: "holder:resource_id" => lease_key)
-- ARGV[1] = holder actor id
-- ARGV[2] = resource_id
-- ARGV[3] = lease_key (e.g. session:lease:{scope}:{resource_id})
--
-- Returns: 1

local holds_key = KEYS[1]
local holder = ARGV[1]
local resource = ARGV[2]
local lease_key = ARGV[3]

redis.call('HSET', holds_key, holder .. ':' .. resource, lease_key)
return 1
