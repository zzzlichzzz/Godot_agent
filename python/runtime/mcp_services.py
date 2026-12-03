"""Optional MCP modeling binding; ordinary transport/tools do not depend on it."""


def modeling_bridge(agent,ports):
    names=('modeling_store','modeling_links','modeling_ai_authority','modeling_core')
    if 'modeling.ai' in agent.disabled() or any(name not in ports for name in names):
        return None
    from python.substrate.editor.modeling_mcp import ModelingMCP
    return ModelingMCP(*(ports[name] for name in names))
