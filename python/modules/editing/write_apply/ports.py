"""Порты применения плана под блокировкой проекта (ADR-0003, R-12)."""


class ProjectWriter(object):
    def check_csharp_sources(self, expected, policy, *, rollback=False):
        raise NotImplementedError

    def read_raw(self, rel):
        raise NotImplementedError

    def write_raw(self, rel, data):
        raise NotImplementedError


class PlanJournal(object):
    def read(self, plan_id):
        raise NotImplementedError

    def append(self, plan_id, record):
        raise NotImplementedError

    def modified_at(self, plan_id):
        raise NotImplementedError


class Backups(object):
    def put(self, plan_id, index, data):
        raise NotImplementedError

    def get(self, token):
        raise NotImplementedError


class ProjectLock(object):
    def acquire(self):
        raise NotImplementedError

    def release(self):
        raise NotImplementedError
