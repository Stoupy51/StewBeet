
#> _your_namespace:calls/fluid/pipe_can_connect
#
# @within	#fluid:v1/pipe_can_connect
#

execute if entity @s[tag=_your_namespace.fluid_tank, y_rotation=-45..45] if score #pipe.in fluid.data matches 3 run scoreboard players set #pipe.out fluid.data 0
execute if entity @s[tag=_your_namespace.fluid_tank, y_rotation=45..135] if score #pipe.in fluid.data matches 5 run scoreboard players set #pipe.out fluid.data 0
execute if entity @s[tag=_your_namespace.fluid_tank, y_rotation=135..-135] if score #pipe.in fluid.data matches 2 run scoreboard players set #pipe.out fluid.data 0
execute if entity @s[tag=_your_namespace.fluid_tank, y_rotation=-135..-45] if score #pipe.in fluid.data matches 4 run scoreboard players set #pipe.out fluid.data 0

