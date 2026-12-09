
#> _your_namespace:custom_blocks/fluid_tank/place_secondary
#
# @executed	at @s
#
# @within	_your_namespace:custom_blocks/fluid_tank/place_main [ at @s ]
#

# Add convention and utils tags, and the custom block tag
tag @s add global.ignore
tag @s add global.ignore.kill
tag @s add smithed.entity
tag @s add smithed.block
tag @s add _your_namespace.custom_block
tag @s add _your_namespace.fluid_tank
tag @s add _your_namespace.vanilla.minecraft_glass

# Add a custom name
data merge entity @s {CustomName: {translate: "_your_namespace.fluid_tank",fallback: "Fluid Tank"}}

# Modify item display entity to match the custom block
item replace entity @s contents with minecraft:furnace[item_model="_your_namespace:fluid_tank"]
function _your_namespace:custom_blocks/compute_brightness

# Apply rotation
execute if score #rotation _your_namespace.data matches 1 run data modify entity @s Rotation[0] set value 180.0f
execute if score #rotation _your_namespace.data matches 2 run data modify entity @s Rotation[0] set value 270.0f
execute if score #rotation _your_namespace.data matches 3 run data modify entity @s Rotation[0] set value 0.0f
execute if score #rotation _your_namespace.data matches 4 run data modify entity @s Rotation[0] set value 90.0f

# Fluid part
tag @s add fluid.tank
scoreboard players set @s fluid.transfer_rate 100
scoreboard players set @s fluid.max_storage.0 8000
scoreboard players set @s fluid.io.up 1
scoreboard players set @s fluid.io.down -1
function fluid:v1/api/init_tank

