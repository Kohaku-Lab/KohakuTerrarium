"""Projects: working folders that group saved and running sessions.

``paths`` makes project keys and ids, ``store`` persists saved projects,
``marks`` has the sessions that are pinned or put away,
``membership`` assigns sessions to projects, ``ops`` is the shared surface
used by ``/api/projects``, the session lists, and ``studio.persistence``.
"""

from kohakuterrarium.studio.persistence.projects.marks import (
    SessionMarks,
    forget_marks,
    mark_sessions,
    marks_now,
    out_of_sight,
    session_marks,
)
from kohakuterrarium.studio.persistence.projects.membership import (
    UNASSIGNED,
    ProjectRoot,
    ProjectView,
)
from kohakuterrarium.studio.persistence.projects.ops import (
    add_project,
    annotate_rows,
    annotate_teams,
    build_view,
    forget_project,
    get_session_order,
    last_folder,
    list_projects,
    live_locations,
    reorder_projects,
    session_scope,
    set_session_order,
    update_project,
)
from kohakuterrarium.studio.persistence.projects.paths import (
    normalize_node,
    normalize_path,
    project_id,
)
from kohakuterrarium.studio.persistence.projects.store import projects_path

__all__ = [
    "UNASSIGNED",
    "ProjectRoot",
    "ProjectView",
    "SessionMarks",
    "add_project",
    "annotate_rows",
    "annotate_teams",
    "build_view",
    "forget_marks",
    "forget_project",
    "get_session_order",
    "last_folder",
    "list_projects",
    "live_locations",
    "mark_sessions",
    "marks_now",
    "normalize_node",
    "normalize_path",
    "out_of_sight",
    "project_id",
    "projects_path",
    "reorder_projects",
    "session_marks",
    "session_scope",
    "set_session_order",
    "update_project",
]
