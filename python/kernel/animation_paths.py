"""Shared path policy for local Godot animation properties in actions and .tres."""
import re


def property_track_path(value):
    node, *subnames = value.split(':')
    return (bool(subnames) and (node == '.' or all(re.fullmatch(r'%?[\w-][\w -]*', part) for part in node.split('/')))
            and all(re.fullmatch(r'[\w-][\w -]*', part) for part in subnames))
