
#> _your_namespace:calls/smithed_crafter/unjank
#
# @within	#smithed.crafter:block/place
#

execute if block ~ ~ ~ barrel if data storage smithed.custom_block:main {blockApi: {id: "smithed:crafter"}} run data modify block ~ ~ ~ components."minecraft:custom_data".unjank.container_id set value "smithed.crafter:crafter"

