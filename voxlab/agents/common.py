import uuid

from mistralai import agents

from ..controllers.base import PCController, RepoController


class ControllerRegistry[ControllerT]:
    def __init__(self) -> None:
        self._controllers: dict[str, ControllerT] = {}

    def register(self, controller: ControllerT) -> str:
        controller_id = uuid.uuid4().hex
        self._controllers[controller_id] = controller
        return controller_id

    def get(self, controller_id: str) -> ControllerT:
        try:
            return self._controllers[controller_id]
        except KeyError as exc:
            raise RuntimeError("Contrôleur de session inconnu") from exc

    def unregister(self, controller_id: str) -> None:
        self._controllers.pop(controller_id, None)


repo_controllers: ControllerRegistry[RepoController] = ControllerRegistry()
pc_controllers: ControllerRegistry[PCController] = ControllerRegistry()


class RepoSessionInput(agents.SessionInput):
    input_id = "voxlab.repo_controller"
    controller_id: str


class PCSessionInput(agents.SessionInput):
    input_id = "voxlab.pc_controller"
    controller_id: str
