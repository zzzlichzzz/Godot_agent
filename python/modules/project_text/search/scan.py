"""One filtered traversal per query. Timings are local to this invocation."""
from dataclasses import replace
from time import perf_counter_ns

from .domain import core, locations


def search(ctx, query, offset, *, metrics, details):
    started = perf_counter_ns() if metrics else 0
    scan = query if offset is None else replace(query, max_results=offset + query.max_results + 1)
    fs = ctx.port('fs')
    policy = ctx.path_policy

    def accept(row):
        rel = row['path']
        if row['type'] == 'dir':
            return core.descend(query, rel) and policy.can_descend(rel)
        return core.is_candidate(query, rel) and policy.can_read(rel)

    paths = fs.list_files_filtered(accept) if query.needles and query.extensions else ()
    enumerated = perf_counter_ns() if metrics else 0
    counts = [0] * len(query.needles)
    rows = []
    truncated = False
    scanned = matched = hits = read_ns = match_ns = 0
    for rel in paths:
        if not policy.can_read(rel) or not core.is_candidate(query, rel):
            continue
        if metrics:
            tick = perf_counter_ns()
        try:
            text = fs.read_text(rel)
        except OSError:
            continue  # Unreadable and oversized files do not count as scanned.
        finally:
            if metrics:
                read_ns += perf_counter_ns() - tick
        if metrics:
            tick = perf_counter_ns()
        found = core.find(query, text)
        if metrics:
            match_ns += perf_counter_ns() - tick
            scanned += 1
            count = len(found[2][0])  # One literal key; a line counts once.
            hits += count
            matched += int(bool(count))
        if truncated:
            continue  # Only metrics need the rest of the selection.
        extension = core.file_extension(rel) if details else ''
        groups = [] if extension in ('.gd', '.cs') else None
        batch, stop, truncated = core.collect(scan, rel, found, counts, skip=offset or 0, hit_groups=groups)
        if groups and len(rows) < query.max_results:
            # The extra row used to determine next_offset isn't part of the displayed page.
            visible = batch[:query.max_results - len(rows)]
            locations.annotate(text, found[0], visible, groups, query if extension == '.cs' else None)
        rows.extend(batch)
        if stop and not metrics:
            break

    result = {'matches': rows[:query.max_results], 'truncated': truncated}
    if offset is not None:
        result['next_offset'] = offset + query.max_results if truncated else None
    if metrics:
        end = perf_counter_ns()
        result['metrics'] = {
            'elapsed_ms': (end - started) / 1e6,
            'enumerate_ms': (enumerated - started) / 1e6,
            'read_ms': read_ns / 1e6, 'match_ms': match_ns / 1e6,
            'prepare_ms': (end - enumerated - read_ns - match_ns) / 1e6,
            'files_scanned': scanned, 'files_matched': matched, 'matches': hits,
        }
    return result
