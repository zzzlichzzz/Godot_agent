@tool
extends TabContainer
## One public editor main screen; existing owners keep their own command state.
var modeling: Control
var graphics: Control
var animation: Control
var chat_source: Callable
var _links: RefCounted

func _ready() -> void:
	name = "GodotAgentWorkbench"
	size_flags_horizontal = Control.SIZE_EXPAND_FILL
	size_flags_vertical = Control.SIZE_EXPAND_FILL
	modeling = preload("modeling/workspace.gd").new()
	modeling.name = "Моделирование"; modeling.chat_source = chat_source; add_child(modeling)
	graphics = preload("graphics/workspace.gd").new()
	graphics.name = "Графика"; graphics.chat_source = chat_source; add_child(graphics)
	animation = preload("graphics/animation_workspace.gd").new()
	animation.name = "Анимация"; animation.chat_source = chat_source; add_child(animation)
	for workspace in [modeling,graphics,animation]:
		if workspace.publication != null:
			workspace.publication.files_changed.connect(func(_paths): EditorInterface.get_resource_filesystem().scan())
	set_tab_icon(0,preload("agent_theme.gd").icon("MeshInstance3D"))
	set_tab_icon(1,preload("agent_theme.gd").first_icon(["ImageTexture","Texture2D"]))
	set_tab_icon(2,preload("agent_theme.gd").first_icon(["AnimatedTexture","Animation"]))
	if modeling.publication != null and graphics.publication != null:
		modeling.publication.automatic_toggle.toggled.connect(func(enabled): graphics.publication.set_automatic(enabled))
		graphics.publication.automatic_toggle.toggled.connect(func(enabled): modeling.publication.set_automatic(enabled))
		_links = preload("resource_links.gd").new(); _links.attach(self)

func open_graphics(path: String) -> void:
	current_tab = 1
	if graphics.publication != null: graphics.load_path(path)
