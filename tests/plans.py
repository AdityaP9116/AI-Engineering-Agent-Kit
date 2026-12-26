"""Stand in for the owner's yes, so that a test can reach the steps after it."""

from aek import plan_yes
from aek.core import required


def owner_approves(root, conn, key):
    task = required(conn, "workflow", key)
    project = (task.get("contract") or task).get("project", "sample")
    preview = plan_yes.approve(root, conn, project, key)
    return plan_yes.approve(root, conn, project, key, approver="owner", approval=preview["digest"])
