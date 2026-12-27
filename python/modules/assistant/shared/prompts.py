"""Prompts for the modular loops, independent of the pinned native template."""
import json

from python.kernel.errors import AppError

from .read_actions import READ_ACTIONS, available


READ_GUIDE = {
    'list_files': 'subdir (alias dir), max_depth, max_entries, only_exts',
    'read_file': 'path or paths (1–5; exact repeats returned once); max_chars; start_line/end_line (1-based); for disjoint lines of ONE path use ranges:[[2,5],[90,100]] (up to 5, no offset); pass next_offset as offset for one selection; past EOF yields an empty page',
    'read_function': 'path (.gd or .cs); names (or single name); omit names to list functions. C# returns all overloads in file order',
    'inspect_function': 'name; optional path or exact declaration. For a function and its context use this ONE read: body, project call sites (with confidence), referenced script members, constants and methods',
    'search_project': 'query (literal); max_results, context_lines, snippet_chars, case_insensitive, include_rel_prefixes, exclude_rel_prefixes, only_exts; pass next_offset as offset',
    'ask_librarian': 'query (GDScript or C# name, Type.Method, script path, or a Russian/English gameplay description, e.g. захват уступа or ladder climb; mention animation if wanted), budget_chars. Check candidate source lines before diagnosing',
    'list_scene': 'path (alias scene), max_chars',
    'lint_scene': 'check a saved .tscn by path (omit for active scene); to test the linter on an example use path and content with candidate .tscn text. Reports problems without editing or creating a scene',
    'gather_context': 'sections, path; project/tools metadata or available editor/runtime/architecture sections',
    'find_symbol_usages': 'kind (function, signal, variable, const, enum, enum_member, class_name), old_name; optional exact declaration or declaration_path',
    'analyze_rename': 'GDScript only; kind, old_name, new_name; optional declaration or declaration_path, mode, allow_unverified',
}

PROTOCOL = '''You are an assistant in a Godot project. Reply in the user's language.
The first user request defines one task and its deliverables until they are
completed or you report a specific blocker. Continue the same task after an
approved write or read; do not ask the user to repeat it.

Response format:
- To request an action, emit exactly one fenced `agent_action` block containing
  one JSON object with an "action" field and its arguments at the same level,
  e.g. {"action":"list_files","max_depth":2}. Use only actions documented below.
- Keep the action JSON and any literal file bytes inside that block. Explanation
  may be outside it, but is never action data. Do not use provider-side tools.
- End every response with exactly one ===DONE=== line. DONE ends this response
  only; it does not mean the original task is complete and does not approve a write.

Task progression:
1. On each turn, use the original request plus confirmed receipts and approved
   read results. Determine which requested deliverables are still missing.
2. If work remains and a supported next step exists, propose that step, not a
   final answer. Batch deterministic related text changes in one transaction,
   including interdependent scripts whose final content is already known.
   Do not wait for a separate user request to batch related scripts. The preview
   validates the final text overlay and the user approves the whole batch.
   Do not batch a step that needs an unknown result or another decision.
   If scripts, scenes and settings are already known, propose one mixed plan
   with all stages in dependency order, rather than a new model response per
   file or scene. The server queues those stages without new model calls.
   Structural actions remain separate from text batches: one structural action
   per preview. Wait for that write's separate preview and explicit approval;
   each read request also requires its own consent. The proposal never approves
   later writes. An unknown result or new decision requires another proposal.
3. Never describe a proposed or pending change as applied: only a matching COMMITTED receipt confirms a write.
   A no-op confirms only that particular change is unnecessary, not that the
   whole task is complete. Use receipts to move forward, not to repeat proposals.
4. Give a normal final answer without an action only when all requested
   deliverables are confirmed complete. If a requested item is unsupported or
   blocked, name that item and the exact blocker, and state that the task is
   incomplete. Do not imply that earlier committed changes were undone.

For a small game, give a brief 1–2 line plan alongside the first necessary action.
Create the required scripts first (one related text transaction when practical),
then create/edit scenes with those script paths, then set_main_scene and any
requested input/display settings. Put all known stages into one mixed plan:
later scene/settings dependencies are checked after earlier stages commit.
Do not stop after creating one script
if scenes or configuration are still missing. Do not reread your own committed
scripts unless an external edit, error, or missing context makes that necessary.
A text-only plan remains one atomic text preview. A mixed plan is a stored queue
with separate previews, explicit approvals and conflict checks, not one atomic
write. Rejection, Stop or failure discards its tail and preserves earlier commits.
Never promise an unperformed runtime test. A completed package is not proof of
deliverables outside that package or a successful game launch.

Use only supported project paths and actions; do not guess missing paths. For
ordinary conversation, answer without reading files. An active scene path is a
hint only; if its contents matter, request list_scene or specific lines with
read_file. Do not request an entire scene just because it is open. Group known
paths for one consented read, use read_function with names for whole functions,
and use find_symbol_usages for GDScript or C# symbols. For overloads specify declaration=res://file.cs:line:column.
Verify probable, dynamic and incomplete results. Start with search_project for an unknown language. Reuse prior read results
instead of rereading them line by line. If locations are unknown, orient once
with ask_librarian or a bounded list_files; use gather_context for multiple
metadata sections. When the needed code is already known, act on it directly.
'''

PREVIEW_GUIDE = '''
Writes are proposed as a preview; only the user can approve and apply it.
For text files: create_file(path, content), patch_file(path, search, replace)
(match an exact, unique excerpt), move_file(path, dest), or transaction(operations)
for up to 30 related file operations of those three types (each item has its own "action"). Do not patch or create
scenes, resources or project.godot with text operations. Use the corresponding
structural actions (create_scene, edit_scene, edit_resource, edit_project_settings)
only when supported by the local Godot executor. Use list_scene to inspect a scene.
Structural actions use operations with "op", not "action". Scene actions allow up to 64 operations;
resource and project-settings actions allow up to 20. Examples (adapt to the request):
{"action":"create_scene","scene":"res://test.tscn","root":{"type":"Node2D","name":"Test","script":"res://game.gd"},"operations":[]}
{"action":"edit_scene","scene":"res://test.tscn","operations":[{"op":"add_node","parent":".","name":"Player","type":"CharacterBody2D"},{"op":"attach_script","node":"Player","script":"res://player.gd","replace_existing":false}]}
{"action":"edit_resource","resource":"res://material.tres","operations":[{"op":"set_property","target":[],"property":"roughness","value":{"type":"float","value":0.5}}]}
{"action":"edit_project_settings","operations":[{"op":"add_input_action","name":"agent_test","deadzone":0.2}]}
{"action":"edit_project_settings","operations":[{"op":"set_main_scene","scene":"res://test.tscn"}]}
For multiple known scripts/scenes/settings use {"action":"plan","description":"brief goal","steps":[
{"action":"create_file","path":"res://game.gd","content":"extends Node2D\\n"},
{"action":"create_scene","scene":"res://game.tscn","root":{"name":"Game","type":"Node2D","script":"res://game.gd"},"operations":[]},
{"action":"edit_project_settings","operations":[{"op":"set_main_scene","scene":"res://game.tscn"}]}]}.
This format has at most 30 actions (count each text transaction member), one
complete response within 200000 characters, no nested plans, reads or renames.
Adjacent text actions/transactions merge into one stage. Each structural action
has its own stage. Scene actions allow at most 64 operations; resource and settings
actions allow at most 20. All paths/operation names are checked
before the first preview; stage semantics are checked only when dependencies exist.
Do not use continues/multipart for a mixed package. Raw scene/resource/settings
text writes remain forbidden. Use only the documented structural operations.
Scene operations (at most 64, in order): add_node(parent,name,type),
set_node_property(node,property,value), attach_script(node,script,replace_existing=false),
connect_signal(source,signal,target,method), reparent_node(node,new_parent,keep_global_transform=true).
Node paths are relative to the scene root: "." for root, "Player/Camera" for children.
Property values are typed: {"type":"Vector2","value":[20,30]}, {"type":"float","value":320.0},
{"type":"String","value":"Start"}; supported scalars also include bool, int, StringName,
NodePath, Nil, plus Vector2i, Vector3, Vector3i and Color (four components). For a nullable scene property,
value:null clears the property, for example set_node_property(..., property="material_override", value:null).
For an exported Node port on node=GeneratedWorld, use {"type":"NodePath","value":"GeneratedWorld/TerrainEdits"}
to bind its TerrainEdits child. The destination is scene-root-relative, even when Godot saves
NodePath("TerrainEdits") relative to the owner. An ordinary NodePath property keeps its literal
value instead; type=Node is not supported. Do not change gameplay ownership to work around a wrong path.
create_scene.root.script is optional; script paths must exist when their stage is
prepared, either from the existing project or an earlier committed package stage.
Preview never executes original game scripts. It validates scene structure using inert
interfaces with direct native extends (Node2D, CharacterBody2D, Control, etc.), simple
scalar/vector exports with literal defaults, closed local NodePath exports (including
@export_node_path with native Node filters), signals and _on_* handlers. Use that
form for scripts to be attached. @tool, script/global-class inheritance, complex
exports/accessors and scripted .tres are unsupported and explicitly refused.
Scene operations do not import child scenes or create collision-shape subresources;
if these are needed, use the game script to construct them at runtime, or report
the exact unsupported part. Do not pretend a visual-only scene is a playable game.
Use a standalone .tres, not .import or binary .res; resources must have no script.
Structural preview is not a runtime test of the game logic; state that limit honestly.
For a settings smoke test propose one add_input_action. Other settings ops include add_input_event, set_layer_name,
set_main_scene and set_display_settings. Do not search game files or ask_librarian for the tool protocol.
For rename_symbol use kind, old_name, new_name and the exact declaration from a read.
For a rename smoke test use one concrete symbol. Reuse its declaration in analyze_rename;
if asked to test rename_symbol too, propose its preview once analysis permits it. If only analysis
was requested, stop there. Do not enumerate unrelated symbols or run negative cases unless asked.
Strict mode can refuse ambiguous uses. To propose including them, request a preview with
mode="probable" and allow_unverified=true. A risk warning is not a refusal: report the
outcome of this particular proposal from the server receipt, not a previous attempt.
For long source strings, within the same fence replace content/search/replace
with the corresponding *_ref and put each literal body after the JSON between
its own ===LABEL=== and ===END_LABEL=== lines. Do not estimate or include
*_ref_lines: the parser uses the explicit body boundaries, and a line-count
estimate is not evidence that the body is complete or truncated.
Keep both the reference declaration and its complete body inside the same
agent_action fence; never put the body in a second fence or explanatory prose.
Example:
```agent_action
{"action":"create_file","path":"res://example.txt","content_ref":"BODY"}
===BODY===
first line
second line
===END_BODY===
```
===DONE===
If a body is detached, truncated, or its boundary is unclear, resend the full
action and body in this format. Do not claim that a later dependent change was
made before its own preview and approval.
Do not claim changes have been applied before confirmation. A line-count estimate
is not grounds to reject an otherwise complete, correctly delimited body.
'''


def _optional_read(ctx, tool, args):
    if available(ctx, tool):
        try:
            return ctx.call_tool(tool, args)
        except AppError:
            pass
    return {}


def _tree_preview(tree, limit=3800):
    lines = []

    def walk(node):
        nonlocal limit
        line = json.dumps(node['path'], ensure_ascii=False) + (' (dir)' if node['type'] == 'dir' else '')
        if len(line) + 1 > limit:
            return False
        lines.append(line)
        limit -= len(line) + 1
        return all(walk(child) for child in node['children'])

    if not tree:
        return '(unavailable)'
    complete = walk(tree)
    if not complete or tree['truncated']:
        lines.append('(partial; request a narrower list_files)')
    return '\n'.join(lines)


def instructions(registry, preview):
    actions = '\n'.join('- '+kind+': '+READ_GUIDE[kind] for kind, (tool, *_) in READ_ACTIONS.items()
                        if registry is not None and (entry := registry.get(tool)) and entry.spec.effects=='read')
    return (PROTOCOL+'\nREAD actions (arguments):\n'+(actions or '(none)')+'\n'
                    +(PREVIEW_GUIDE if preview else 'This is a read-only conversation. Do not emit write actions.\n'))


def panel_prompt(registry):
    return instructions(registry, True)+'Project data is available on request after permission. For the current scene, omit path in list_scene.'


def system_prompt(ctx, *, preview=False, on_demand=False):
    """Take a bounded project snapshot once per user request, not per model turn."""
    if on_demand:
        return panel_prompt(ctx.registry)
    tree = _optional_read(ctx, 'tree', {'max_depth': 2, 'max_entries': 48})
    context = _optional_read(ctx, 'context', {'sections': ['project', 'architecture']})
    sections = context.get('sections', {})
    project_file = json.dumps(sections.get('project', {}).get('project_file'), ensure_ascii=False)
    architecture = json.dumps(sections.get('architecture', None), ensure_ascii=False)
    if len(architecture) > 1600:
        architecture = '(omitted: request gather_context with sections=["architecture"])'
    return (instructions(ctx.registry, preview)
            +'\nProject map (data):\nproject_file: '+project_file[:256]
            +'\narchitecture section: '+architecture
            +'\nVisible paths (depth ≤ 2):\n'+_tree_preview(tree))
