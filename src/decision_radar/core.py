import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from filelock import FileLock
from pydantic import BaseModel, ConfigDict, Field, ValidationError


def now():
    return datetime.now(timezone.utc).isoformat()


class RadarError(Exception):
    pass


class Value(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    amount: float = Field(ge=0, le=100000000)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    unit: str = Field(min_length=1, max_length=40)
    period: str = Field(min_length=1, max_length=40)


class Assumption(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,64}$")
    statement: str = Field(min_length=1, max_length=1000)
    baseline: Value
    source_url: str = Field(min_length=1, max_length=2000)
    baseline_date: str
    observation: dict | None = None
    review_note: str = Field(default="", max_length=2000)


class DecisionInput(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,64}$")
    title: str = Field(min_length=1, max_length=200)
    context: str = Field(default="", max_length=4000)
    owner: str = Field(min_length=1, max_length=200)
    status: str = Field(default="active", pattern=r"^(active|closed)$")
    review_date: str = ""
    assumptions: list[Assumption] = Field(min_length=1, max_length=50)


def compare(baseline, observation):
    if not observation or observation.get("status") != "ok":
        return "source_unavailable" if observation else "unreviewed"
    try:
        a, b = Value.model_validate(baseline), Value.model_validate(observation["value"])
    except (ValidationError, KeyError, TypeError):
        return "needs_review"
    if (a.currency, a.unit, a.period) != (b.currency, b.unit, b.period):
        return "needs_review"
    return "no_change_detected" if a.amount == b.amount else "needs_review"


class Store:
    def __init__(self, path, writable=False):
        self.path = Path(path)
        self.writable = writable
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = FileLock(str(self.path) + ".lock")

    def _read(self):
        if not self.path.exists():
            return {"schema_version": 1, "decisions": {}, "tombstones": []}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if data["schema_version"] != 1 or not isinstance(data["decisions"], dict) or not isinstance(data["tombstones"], list):
                raise ValueError()
            for item in data["decisions"].values():
                DecisionInput.model_validate({k: v for k, v in item.items() if k in DecisionInput.model_fields})
                if not isinstance(item["version"], int) or not isinstance(item["audit"], list):
                    raise ValueError()
            return data
        except (ValueError, KeyError, TypeError, ValidationError):
            raise RadarError("STORE_CORRUPT: Store is invalid. Restore it from a backup; it was not reset.")
        except OSError:
            raise RadarError("STORE_UNAVAILABLE: Cannot read store. Check local permissions.")

    def _write(self, data):
        temp = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.path.parent, delete=False) as f:
                temp = f.name
                json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temp, self.path)
        except (OSError, ValueError):
            raise RadarError("STORE_UNAVAILABLE: Could not save. Check local permissions and disk space.")
        finally:
            if temp and os.path.exists(temp):
                os.unlink(temp)

    def _permit(self, approval):
        if not self.writable:
            raise RadarError("PERMISSION_DENIED: Caller is read-only. Use an authorized host.")
        if approval != "approved":
            raise RadarError("APPROVAL_REQUIRED: Review the exact change and approve it in the host.")

    def get(self, decision_id):
        with self.lock:
            data = self._read()
            if decision_id not in data["decisions"]:
                raise RadarError("NOT_FOUND: Decision does not exist. Check its ID.")
            return data["decisions"][decision_id]

    def create(self, decision, approval):
        self._permit(approval)
        try:
            item = DecisionInput.model_validate(decision).model_dump()
        except ValidationError:
            raise RadarError("INVALID_INPUT: Decision data is invalid. Check required fields and value formats.")
        if len({a['id'] for a in item['assumptions']}) != len(item['assumptions']):
            raise RadarError("INVALID_INPUT: Assumption IDs must be unique.")
        with self.lock:
            data = self._read()
            if item['id'] in data['decisions'] or any(t['decision_id'] == item['id'] for t in data['tombstones']):
                raise RadarError("DUPLICATE: Decision ID has already been used. Choose another ID.")
            stamp = now()
            item.update(version=1, created_at=stamp, updated_at=stamp, audit=[{"action":"create", "actor":"local user", "timestamp":stamp, "changed_fields":list(item)}])
            data['decisions'][item['id']] = item
            self._write(data)
            return item

    def update(self, decision_id, expected_version, patch, approval):
        self._permit(approval)
        if not isinstance(patch, dict) or not patch or not set(patch) <= {"title", "context", "owner", "status", "review_date", "assumptions"}:
            raise RadarError("INVALID_INPUT: Patch contains unsupported fields or is empty.")
        with self.lock:
            data = self._read()
            item = data['decisions'].get(decision_id)
            if item is None:
                raise RadarError("NOT_FOUND: Decision does not exist. Check its ID.")
            if item['version'] != expected_version:
                raise RadarError("VERSION_CONFLICT: Decision changed. Reload and request approval again.")
            candidate = {k: item[k] for k in DecisionInput.model_fields}
            candidate.update(patch)
            try:
                candidate = DecisionInput.model_validate(candidate).model_dump()
            except ValidationError:
                raise RadarError("INVALID_INPUT: Patch is invalid. Check field formats.")
            stamp = now()
            item.update(candidate)
            item.update(version=expected_version+1, updated_at=stamp)
            item['audit'].append({"action":"update", "actor":"local user", "timestamp":stamp, "changed_fields":list(patch)})
            self._write(data)
            return item

    def delete(self, decision_id, expected_version, approval):
        self._permit(approval)
        with self.lock:
            data = self._read()
            item = data['decisions'].get(decision_id)
            if item is None:
                raise RadarError("NOT_FOUND: Decision does not exist. Check its ID.")
            if item['version'] != expected_version:
                raise RadarError("VERSION_CONFLICT: Decision changed. Reload and request approval again.")
            data['tombstones'].append({"decision_id":decision_id, "version":expected_version, "action":"delete", "actor":"local user", "timestamp":now(), "audit":item['audit']})
            del data['decisions'][decision_id]
            self._write(data)
            return {"deleted":True, "decision_id":decision_id}

