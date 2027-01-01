import asyncio
import uuid
from dataclasses import dataclass
from typing import Any

from .events import EventLog


@dataclass(frozen=True)
class ApprovalRequest:
    approval_id: str
    callback_id: str
    turn_id: str
    agent: str
    title: str
    tool: str
    arguments: Any


class ApprovalCenter:
    def __init__(self, events: EventLog) -> None:
        self._events = events
        self._pending: dict[str, tuple[ApprovalRequest, asyncio.Future[bool]]] = {}

    async def request(
        self,
        *,
        agent: str,
        turn_id: str,
        callback_id: str,
        title: str,
        tool: str,
        arguments: Any,
    ) -> bool:
        approval_id = uuid.uuid4().hex
        request = ApprovalRequest(
            approval_id=approval_id,
            callback_id=callback_id,
            turn_id=turn_id,
            agent=agent,
            title=title,
            tool=tool,
            arguments=arguments,
        )
        future = asyncio.get_running_loop().create_future()
        self._pending[approval_id] = (request, future)
        self._events.emit(
            "approval",
            title,
            agent=agent,
            data={
                "approval_id": approval_id,
                "callback_id": callback_id,
                "turn_id": turn_id,
                "tool": tool,
                "arguments": arguments,
            },
        )
        try:
            return await future
        finally:
            self._pending.pop(approval_id, None)

    def resolve(self, approval_id: str, decision: str) -> None:
        if decision not in {"allow", "deny"}:
            raise ValueError("Décision invalide")
        try:
            request, future = self._pending[approval_id]
        except KeyError as exc:
            raise KeyError("Approbation inconnue ou déjà traitée") from exc
        if future.done():
            raise KeyError("Approbation inconnue ou déjà traitée")
        future.set_result(decision == "allow")
        self._events.emit(
            "approval_result",
            "Action approuvée" if decision == "allow" else "Action refusée",
            agent=request.agent,
            data={"approval_id": approval_id, "decision": decision},
        )

    def cancel_all(self) -> None:
        for request, future in list(self._pending.values()):
            if not future.done():
                future.set_result(False)
            self._events.emit(
                "approval_result",
                "Approbation annulée à la fermeture de la session",
                agent=request.agent,
                data={"approval_id": request.approval_id, "decision": "deny"},
            )

    @property
    def pending_count(self) -> int:
        return len(self._pending)
