"""One wire selector shared by ordinary chat and its actual connection probe."""
import python.substrate.llm.api.responses_compat as responses_compat


def select(protocol,openai,anthropic):
    if protocol=='responses':return responses_compat
    return anthropic if protocol=='anthropic' else openai
