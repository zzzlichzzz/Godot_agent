"""Project policy and the public projection stay with the context owner."""
from python.kernel.errors import AppError
from python.modules.context.shared.context_section import ContextSection, unavailable

from . import projection


class LocalSection(ContextSection):
    explicit_only = True

    def __init__(self, name):
        super().__init__(name, self._collect)

    def bind(self, ctx):
        self._ctx = ctx

    def _collect(self, target):
        local = self._ctx.port("local_editor")
        try:
            data = local.snapshot(self.name)
        except AppError as exc:
            return unavailable(exc.details["reason"])
        if self.name == "editor_metadata":
            if data.get("ready") is not True:
                return unavailable("no_bridge")
            try:
                return {"referenced": projection.metadata_references(local.metadata(), "res://" + target["path"])}
            except FileNotFoundError:
                return {"referenced": False}
            except (OSError, AppError, ValueError):
                return unavailable("metadata_unavailable")
        if self.name == "runtime":
            if type(data.get("running")) is not bool:
                return unavailable("no_bridge")
            fields = {"running": data["running"]}
        else:
            fields = projection.editor_fields(data, self._ctx.path_policy)
        return projection.with_revision(fields, target.get("if_revision", {}).get(self.name))
