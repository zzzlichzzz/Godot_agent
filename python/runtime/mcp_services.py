"""Optional MCP modeling binding; ordinary transport/tools do not depend on it."""


def modeling_bridge(agent,ports):
    names=('modeling_store','modeling_links','modeling_ai_authority','modeling_core','modeling_sessions')
    if 'modeling.ai' in agent.disabled() or any(name not in ports for name in names):
        return None
    from python.substrate.editor.modeling_mcp import ModelingMCP
    core=ports['modeling_sessions'].compose(ports['modeling_core'])
    return ModelingMCP(ports['modeling_store'],ports['modeling_links'],
                       ports['modeling_ai_authority'],core)


def graphics_bridge(agent,ports):
    names=('graphics_store','graphics_links','graphics_ai_authority','graphics_drafts')
    if 'graphics.editor' in agent.disabled() or any(name not in ports for name in names): return None
    from python.substrate.editor.graphics_mcp import GraphicsMCP
    return GraphicsMCP(*(ports[name] for name in names))


def animation_bridge(agent, ports):
    names=('animation_store','animation_links','animation_ai_authority','animation_drafts')
    if 'graphics.animation' in agent.disabled() or any(name not in ports for name in names): return None
    from python.substrate.editor.animation_mcp import AnimationMCP
    return AnimationMCP(*(ports[name] for name in names))
