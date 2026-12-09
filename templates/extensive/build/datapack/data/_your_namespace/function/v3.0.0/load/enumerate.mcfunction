
#> _your_namespace:v3.0.0/load/enumerate
#
# @within	#_your_namespace:enumerate
#

# If current major is too low, take this whole version, so an older version's minor and patch do not stay
execute unless score #_your_namespace.major load.status matches 3.. run scoreboard players set #_your_namespace.patch load.status 0
execute unless score #_your_namespace.major load.status matches 3.. run scoreboard players set #_your_namespace.minor load.status 0
execute unless score #_your_namespace.major load.status matches 3.. run scoreboard players set #_your_namespace.major load.status 3

# If current minor is too low, take this minor and its patch (only if major is correct)
execute if score #_your_namespace.major load.status matches 3 unless score #_your_namespace.minor load.status matches 0.. run scoreboard players set #_your_namespace.patch load.status 0
execute if score #_your_namespace.major load.status matches 3 unless score #_your_namespace.minor load.status matches 0.. run scoreboard players set #_your_namespace.minor load.status 0

# If current patch is too low, set it to the current patch (only if major and minor are correct)
execute if score #_your_namespace.major load.status matches 3 if score #_your_namespace.minor load.status matches 0 unless score #_your_namespace.patch load.status matches 0.. run scoreboard players set #_your_namespace.patch load.status 0

