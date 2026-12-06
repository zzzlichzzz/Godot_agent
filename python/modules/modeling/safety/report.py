"""Bounded deterministic report state; output truncation never erases a verdict."""
import hashlib
import json
from .profile import CLEARANCE, PROFILE, assumptions


def digest(value):
    return hashlib.sha256(value if isinstance(value, bytes) else value.encode('utf-8')).hexdigest()


def stable(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False)


class Report:
    def __init__(self, budget):
        self.budget, self.unknown, self.unsafe = budget, False, False
        self.data = dict(schema_version=1, profile=PROFILE, document_valid=None,
            qualification='unverified', claim='conditional_world_baked_numeric_model',
            renderer_evidence='not_attested', source_digest=None, request_digest=None,
            clearance_m=float(CLEARANCE), assumptions=assumptions(), reasons=[], findings=[],
            findings_truncated=False, reason_details_truncated=False, addressed_findings_total=0,
            coverage=dict(method='exact_static_geometry', complete=False, sample_only=False,
                          certified_intervals=0, poses=0, pairs=0))

    def reason(self, code, **details):
        self.unknown = True
        row = dict(code=code, **details)
        if not any(r['code'] == code for r in self.data['reasons']) and len(self.data['reasons']) < 24:
            self.data['reasons'].append(row)

    def finding(self, row, unsafe=False):
        self.unsafe |= unsafe
        self.unknown |= not unsafe
        self.data['addressed_findings_total'] += 1
        if len(self.data['findings']) < self.budget.limits['max_findings']:
            self.data['findings'].append(row)
        else:
            self.data['findings_truncated'] = True

    def unresolved_findings(self, rows, total):
        for row in rows:
            self.finding(row)
        omitted = total-len(rows)
        if omitted > 0:
            self.unknown = True
            self.data['addressed_findings_total'] += omitted
            self.data['findings_truncated'] = True

    def finish(self):
        self.data['qualification'] = 'unsafe' if self.unsafe else ('unverified' if self.unknown else 'qualified')
        self.data['coverage']['complete'] = not self.unknown and not self.unsafe
        self.data['coverage']['poses'] = self.budget.used['max_poses']
        self.data['coverage']['pairs'] = self.budget.used['max_pairs']
        self.data['budget_used'] = dict(self.budget.used)
        limit = self.budget.limits['max_report_bytes']
        while len(stable(self.data).encode('utf-8')) > limit and self.data['findings']:
            self.data['findings'].pop()
            self.data['findings_truncated'] = True
        if len(stable(self.data).encode('utf-8')) > limit:
            self.data['reasons'] = [dict(code=row['code']) for row in self.data['reasons']]
            self.data['reason_details_truncated'] = True
        return self.data
