from typing import Annotated

from mistralai import agents

from .common import RepoSessionInput, repo_controllers


@agents.tool(annotations=agents.ToolAnnotations(read_only_hint=True))
def repo_list_files(
    path: str,
    session: Annotated[RepoSessionInput, agents.Depends()],
) -> list[str]:
    """Liste au maximum 200 entrées dans le dépôt autorisé."""
    return repo_controllers.get(session.controller_id).list_files(path or ".")


@agents.tool(annotations=agents.ToolAnnotations(read_only_hint=True))
def repo_read_file(
    path: str,
    session: Annotated[RepoSessionInput, agents.Depends()],
) -> str:
    """Lit un fichier texte UTF-8 dans le dépôt autorisé."""
    return repo_controllers.get(session.controller_id).read_file(path)


@agents.tool
def repo_write_file(
    path: str,
    content: str,
    session: Annotated[RepoSessionInput, agents.Depends()],
) -> str:
    """Écrit un fichier texte dans le dépôt autorisé, jamais dans .git."""
    return repo_controllers.get(session.controller_id).write_file(path, content)


@agents.tool
def repo_run_command(
    command: str,
    session: Annotated[RepoSessionInput, agents.Depends()],
) -> str:
    """Exécute une commande Git en lecture ou une commande de test allowlistée."""
    return repo_controllers.get(session.controller_id).run_command(command)


def build_repo_agent(model: str) -> agents.Agent:
    return agents.Agent(
        model=model,
        name="voxlab-repo",
        instructions=(
            "Tu es l’agent dépôt de VoxLab. Réponds en français. Travaille uniquement "
            "dans le dépôt fourni. Lis le code avant de le modifier, fais la plus petite "
            "modification utile et utilise seulement les outils autorisés. Ne touche jamais "
            "à .git et ne pousse aucun commit. Annonce chaque action avant son approbation."
        ),
        tools=[repo_list_files, repo_read_file, repo_write_file, repo_run_command],
        environment=agents.NoSandbox(),
        permission_mode="ask",
    )
