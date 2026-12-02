"""Pure depth-first relative-path ordering, without filesystem IO or access policy."""


def native_walk_order(paths):
    """Order normalized relative file paths without changing or reading their inputs."""
    def key(path):
        parts = path.split('/')
        return tuple((1, part) for part in parts[:-1]) + ((0, parts[-1]),)

    return sorted(paths, key=key)
