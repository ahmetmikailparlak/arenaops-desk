"""Block 7: Human-in-the-loop approval gate with idempotent single execution and audit log."""
from datetime import datetime, timezone
import json
from pathlib import Path
import secrets

from arenaops import settings


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


class ApprovalGate:
    """Manages pending risky actions so no roster change executes without a human admin."""

    def __init__(self, state_dir: Path = settings.STATE_DIR):
        self.state_dir = Path(state_dir)
        self.pending_dir = self.state_dir / "pending"
        self.approved_file = self.state_dir / "approved_changes.json"
        self.audit_file = self.state_dir / "audit.jsonl"

    def _audit(self, event: str, **fields) -> None:
        self.state_dir.mkdir(parents=True, exist_ok=True)
        entry = {"ts": _now_iso(), "event": event, **fields}
        with self.audit_file.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry) + "\n")

    def _ticket_path(self, req_id: str) -> Path:
        return self.pending_dir / f"{req_id}.json"

    def create_pending(self, action: str, payload: dict, user_reason: str) -> dict:
        """Save a pending approval ticket; never executes the risky action."""
        self.pending_dir.mkdir(parents=True, exist_ok=True)
        req_id = f"REQ-{secrets.token_hex(3).upper()}"
        ticket = {
            "id": req_id,
            "action": action,
            "payload": payload,
            "user_reason": user_reason[:200],
            "status": "pending",
            "created_at": _now_iso(),
        }
        self._ticket_path(req_id).write_text(json.dumps(ticket, indent=2), encoding="utf-8")
        self._audit("pending_created", id=req_id, action=action, payload=payload)
        return ticket

    def list_pending(self) -> list[dict]:
        if not self.pending_dir.exists():
            return []
        tickets = []
        for p in sorted(self.pending_dir.glob("REQ-*.json")):
            data = json.loads(p.read_text(encoding="utf-8"))
            if data.get("status") == "pending":
                tickets.append(data)
        return tickets

    def list_approved_changes(self) -> list[dict]:
        if not self.approved_file.exists():
            return []
        return json.loads(self.approved_file.read_text(encoding="utf-8"))

    def _execute_roster_change(self, ticket: dict) -> str:
        changes = self.list_approved_changes()
        record = {
            "request_id": ticket["id"],
            "applied_at": _now_iso(),
            **ticket["payload"],
        }
        changes.append(record)
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.approved_file.write_text(json.dumps(changes, indent=2), encoding="utf-8")
        p = ticket["payload"]
        return f"Roster updated for {p['team_id']} ({p['match_id']}): {p['player_out']} -> {p['player_in']}"

    def approve(self, req_id: str, admin_name: str = "tournament_admin") -> str:
        """Approve and execute a pending ticket EXACTLY ONCE."""
        path = self._ticket_path(req_id)
        if not path.exists():
            return f"Ticket {req_id} not found."
        ticket = json.loads(path.read_text(encoding="utf-8"))
        if ticket.get("status") != "pending":
            self._audit("duplicate_approve_ignored", id=req_id, status=ticket.get("status"), by=admin_name)
            return f"{req_id} is already {ticket.get('status')}: nothing was run again."

        # Mark approved on disk BEFORE executing so a crash or repeat call can never run it twice
        ticket["status"] = "approved"
        ticket["decided_by"] = admin_name
        ticket["decided_at"] = _now_iso()
        path.write_text(json.dumps(ticket, indent=2), encoding="utf-8")

        result = self._execute_roster_change(ticket)
        self._audit("approved_and_executed", id=req_id, by=admin_name, result=result)
        return f"{req_id} approved by {admin_name}: {result}"

    def deny(self, req_id: str, admin_name: str = "tournament_admin", note: str = "") -> str:
        path = self._ticket_path(req_id)
        if not path.exists():
            return f"Ticket {req_id} not found."
        ticket = json.loads(path.read_text(encoding="utf-8"))
        if ticket.get("status") != "pending":
            return f"{req_id} is already {ticket.get('status')}."
        ticket["status"] = "denied"
        ticket["decided_by"] = admin_name
        ticket["decided_at"] = _now_iso()
        ticket["deny_note"] = note
        path.write_text(json.dumps(ticket, indent=2), encoding="utf-8")
        self._audit("denied", id=req_id, by=admin_name, note=note)
        return f"{req_id} denied by {admin_name}."
