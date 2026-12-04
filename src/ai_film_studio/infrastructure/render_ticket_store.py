"""Atomic local API job records."""

from pathlib import Path

from ai_film_studio.application.local_render_queue import RenderTicket
from ai_film_studio.storyboard.infrastructure.resource_coordination import (
    read_shared_payload,
    replace_shared_json,
)


class LocalRenderTicketStore:
    def __init__(self, root: Path) -> None:
        self._root = root

    def read(self, job_id: str) -> RenderTicket | None:
        data = read_shared_payload(self._root, f"{job_id}.json")
        if data is None:
            return None
        ticket = RenderTicket.model_validate_json(data)
        if ticket.job_id != job_id:
            raise ValueError("Render ticket identity mismatch.")
        return ticket

    def save(self, ticket: RenderTicket) -> None:
        replace_shared_json(self._root, f"{ticket.job_id}.json", ticket.model_dump(mode="json"))

    def job_ids(self) -> list[str]:
        return sorted(path.stem for path in self._root.glob("render-*.json"))
