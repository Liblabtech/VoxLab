from typing import Annotated

from mistralai import agents

from .common import PCSessionInput, pc_controllers


@agents.tool(annotations=agents.ToolAnnotations(read_only_hint=True))
def pc_system_info(
    session: Annotated[PCSessionInput, agents.Depends()],
) -> dict[str, str]:
    """Retourne uniquement la version et l’architecture du système."""
    return pc_controllers.get(session.controller_id).system_info()


@agents.tool(annotations=agents.ToolAnnotations(read_only_hint=True))
def pc_list_files(
    path: str,
    session: Annotated[PCSessionInput, agents.Depends()],
) -> list[str]:
    """Liste les entrées du dossier PC explicitement autorisé."""
    return pc_controllers.get(session.controller_id).list_files(path or ".")


@agents.tool(annotations=agents.ToolAnnotations(read_only_hint=True))
def pc_read_file(
    path: str,
    session: Annotated[PCSessionInput, agents.Depends()],
) -> str:
    """Lit un fichier texte dans le dossier PC explicitement autorisé."""
    return pc_controllers.get(session.controller_id).read_file(path)


@agents.tool
def pc_write_file(
    path: str,
    content: str,
    session: Annotated[PCSessionInput, agents.Depends()],
) -> str:
    """Écrit uniquement dans le dossier VoxLab-Playground autorisé."""
    return pc_controllers.get(session.controller_id).write_file(path, content)


@agents.tool
def pc_launch_app(
    app: str,
    session: Annotated[PCSessionInput, agents.Depends()],
) -> str:
    """Ouvre seulement le Bloc-notes ou la Calculatrice, sans argument."""
    return pc_controllers.get(session.controller_id).launch_app(app)


def build_pc_agent(model: str) -> agents.Agent:
    return agents.Agent(
        model=model,
        name="voxlab-pc",
        instructions=(
            "Tu es l’agent PC de VoxLab. Réponds en français. N’utilise que les outils "
            "fournis et uniquement dans les dossiers et applications autorisés. Ne demande "
            "jamais de shell, de PowerShell, de droits administrateur, d’identifiants, de "
            "registre, de souris, de clavier ou de capture d’écran. Annonce chaque action "
            "avant son approbation."
        ),
        tools=[pc_system_info, pc_list_files, pc_read_file, pc_write_file, pc_launch_app],
        environment=agents.NoSandbox(),
        permission_mode="ask",
    )
