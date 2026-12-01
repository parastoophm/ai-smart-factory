"""Factory incident and problem scenario management.

Supports creating, tracking, and resolving operational incidents across
machine failures, raw material shortages, quality defect surges, supplier
delivery delays, and simultaneous multi-problem scenarios.
"""

from typing import List, Optional

from app.data.models import INCIDENT_ACTIVE, INCIDENT_RESOLVED, Incident


INCIDENT_TYPE_MACHINE_FAILURE = "Makine Arızası"
INCIDENT_TYPE_MATERIAL_SHORTAGE = "Hammadde Eksikliği"
INCIDENT_TYPE_HIGH_DEFECT = "Yüksek Hata Oranı"
INCIDENT_TYPE_SUPPLIER_DELAY = "Tedarikçi Gecikmesi"


class IncidentManager:
    """Tracks active and resolved factory incidents in an event log."""

    def __init__(self, incidents: List[Incident]) -> None:
        self.incidents = incidents

    def _next_incident_id(self) -> str:
        """Generate sequential Turkish incident ID such as OLAY-001."""
        return f"OLAY-{len(self.incidents) + 1:03d}"

    def record_incident(
        self,
        title: str,
        incident_type: str,
        start_hour: int,
        affected_stage: str,
        details: str = "",
    ) -> Incident:
        """Create and log a new active factory incident."""
        incident = Incident(
            incident_id=self._next_incident_id(),
            title=title,
            incident_type=incident_type,
            start_hour=start_hour,
            affected_stage=affected_stage,
            status=INCIDENT_ACTIVE,
            resolution_hour=None,
            details=details,
        )
        self.incidents.append(incident)
        return incident

    def resolve_incident(self, incident_id: str, current_hour: int) -> Incident:
        """Mark a specific incident as resolved at `current_hour`."""
        for inc in self.incidents:
            if inc.incident_id == incident_id:
                inc.status = INCIDENT_RESOLVED
                inc.resolution_hour = current_hour
                return inc
        raise ValueError(f"Olay bulunamadı: {incident_id}")

    def resolve_matching_incidents(
        self,
        incident_type: str,
        current_hour: int,
        affected_stage: Optional[str] = None,
    ) -> int:
        """Resolve all active incidents matching type (and optional stage)."""
        resolved_count = 0
        for inc in self.incidents:
            if inc.status != INCIDENT_ACTIVE or inc.incident_type != incident_type:
                continue
            if affected_stage is not None and inc.affected_stage != affected_stage:
                continue
            inc.status = INCIDENT_RESOLVED
            inc.resolution_hour = current_hour
            resolved_count += 1
        return resolved_count

    def get_active_incidents(self) -> List[Incident]:
        """Return currently active incidents."""
        return [i for i in self.incidents if i.status == INCIDENT_ACTIVE]

    def get_event_log(self) -> List[Incident]:
        """Return all incidents ordered newest first."""
        return list(reversed(self.incidents))
