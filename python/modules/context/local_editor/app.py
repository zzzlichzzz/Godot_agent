"""Project policy and the public projection stay with the context owner."""
from python.kernel.errors import AppError
from python.modules.context.shared.context_section import ContextSection, unavailable

from . import diagnostics, projection


class LocalSection(ContextSection):
    explicit_only = True
    source = "local_editor"

    def __init__(self, name):
        super().__init__(name, self._collect)

    def bind(self, ctx):
        self._ctx = ctx

    def _collect(self, target):
        local = self._ctx.port("local_editor")
        try:
            data = local.snapshot(self.name)
        except AppError as exc:
            if exc.kind not in ("unavailable", "engine_down", "not_found"):
                raise
            reason = exc.details.get("reason")
            return unavailable(reason if reason in ("editor_state_unavailable", "diagnostics_disabled",
                                                      "no_bridge", "no_module") else exc.kind)
        if self.name == "editor_metadata":
            if data.get("ready") is not True:
                return unavailable("no_bridge")
            try:
                return {"referenced": projection.metadata_references(local.metadata(), "res://" + target["path"])}
            except FileNotFoundError:
                return {"referenced": False}
            except (OSError, AppError, ValueError):
                return unavailable("metadata_unavailable")
        if self.name == "diagnostics":
            if data.get("status") != "ok":
                reason = data.get("status")
                return unavailable(reason if reason in ("diagnostics_disabled", "unsupported_engine") else "no_bridge")
            fields = diagnostics.fields(data, self._ctx.path_policy)
        elif self.name == "runtime":
            if type(data.get("running")) is not bool:
                return unavailable("no_bridge")
            fields = {"running": data["running"]}
        else:
            fields = projection.editor_fields(data, self._ctx.path_policy)
        return projection.with_revision(fields, target.get("if_revision", {}).get(self.name))
