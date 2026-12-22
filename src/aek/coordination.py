"""Manual assignment, evidence review and coordination CLI."""

from __future__ import annotations

import platform
from pathlib import Path, PurePosixPath

from aek import environment_registry as env
from aek import knowledge, routing, workspace
from aek.core import MODES, Error, Store, get, identifier, now, project_path, put, records, required

KIND = "agent-assignment"
REVIEW_RETRY = "review_retry"
ACTIVE = {"approved", "workspace-prepared", "handoff-supplied", "execution-confirmed", "results-returned"}
STEPS = {
    "confirm": ("handoff-supplied", "execution-confirmed"),
    "return": ("execution-confirmed", "results-returned"),
    "verify": ("results-returned", "verified"),
    "revise": ("results-returned", "execution-confirmed"),
    "integrate": ("verified", "integration-approved"),
}


def _text(value, name, limit=320):
    return env.bounded_text(value, name, limit)


def _items(value, name, *, required=False):
    if not isinstance(value, list) or len(value) > 16 or (required and not value):
        raise Error(f"Expected a bounded list of {name}")
    return [_text(v, name) for v in value]


def _scope(root, values):
    paths = _items(values, "scope paths")
    for path in paths:
        project_path(root, path)
    return sorted(set(paths))


def _inside(name, scope):
    path = PurePosixPath(name)
    return any(path.is_relative_to(PurePosixPath(allowed)) for allowed in scope)


def _allocations(conn):
    return [row for row in records(conn, KIND) if row["state"] in ACTIVE]


def _resource_claims(conn):
    return _allocations(conn) + [row for row in records(conn, env.RESERVATION) if row["state"] == "reserved"]


def _guard_concurrency(conn, spec, cfg, *, replacing=None):
    active = [row for row in _allocations(conn) if row["id"] != replacing]
    for dependency in spec["dependencies"]:
        if required(conn, KIND, dependency)["state"] not in {"verified", "integration-approved"}:
            raise Error(f"Dependency {dependency} still needs verification")
    if spec["role"] == "specialist":
        specialists = [row for row in active if row["role"] == "specialist"]
        if len(specialists) >= MODES[cfg["project"]["mode"]]["specialists"]:
            raise Error("The execution mode's specialist limit has been reached")
    if spec["role"] == "primary" and any(item["role"] == "primary" for item in active):
        raise Error("An active primary assignment already exists for this project")
    for other in active:
        if "orchestration" in spec or "orchestration" in other:
            from aek.orchestration import normalized_objective

            if normalized_objective(spec["objective"]) == normalized_objective(other["objective"]):
                raise Error("An active assignment already covers this objective")
        if spec["requirements"]["write"] and other["requirements"]["write"] and (
            any(_inside(a, other["scope"]) for a in spec["scope"]) or
            any(_inside(b, spec["scope"]) for b in other["scope"])
        ):
            raise Error(f"Writable task scope conflicts with active assignment {other['id']}")


def _budget(value):
    return env._integer(value, "handoff budget", 100, 10_000)


def _suggestion(root, cfg, conn, key, data):
    allowed = {
        "task_id", "primary", "role", "specialty", "provider", "target", "objective", "base", "scope", "requirements",
        "inputs", "sources", "constraints", "acceptance", "verification", "deliverables", "blockers",
        "review", "depends_on", "context_budget", "orchestration",
    }
    if set(data) - allowed:
        raise Error("Unknown assignment input")
    key = identifier(key)
    if get(conn, KIND, key):
        raise Error(f"Assignment {key} already exists")
    project = cfg["project"]["id"]
    parent = required(conn, "workflow", identifier(data.get("task_id")))
    if parent["stage"] not in {"EXECUTE", "VERIFY"} or not parent.get("plan"):
        raise Error("Approve and plan the parent workflow before proposing delegation")
    repo = env.repository(root, project)
    base = workspace.commit(data.get("base"))
    if not repo["identity"] or env.git(root, "rev-parse", "--verify", f"{base}^{{commit}}").strip() != base:
        raise Error("Approved base is unavailable in the current repository")
    requirements = env.requirements(data.get("requirements", {}))
    host = data.get("provider") or requirements.get("provider")
    if host not in env.AGENTS or requirements.get("provider") not in (None, host):
        raise Error("Choose a consistent Codex or Claude Code host")
    requirements["provider"] = host
    scope = _scope(root, data.get("scope", []))
    if requirements["write"] and not scope:
        raise Error("Writable assignments require an explicit file or directory scope")
    if not requirements["write"] and scope:
        raise Error("Writable scope requires a write assignment")
    dependencies = [identifier(v) for v in _items(data.get("depends_on", []), "assignment dependencies")]
    if key in dependencies:
        raise Error("An assignment cannot depend on itself")
    candidates = records(conn, env.KIND)
    placement = env.rank(candidates, project, requirements, _resource_claims(conn), repo["identity"])
    target_id = identifier(data["target"]) if data.get("target") else placement["recommended"]
    if not any(row["environment"] == target_id and row["eligible"] for row in placement["candidates"]):
        return {"state": "blocked", "placement": placement, "reason": "No eligible requested execution environment"}
    target = required(conn, env.KIND, target_id)
    role = data.get("role", "specialist")
    if role not in {"primary", "specialist"}:
        raise Error("Assignment role must be primary or specialist")
    model = routing.recommend(parent["task"], cfg.get("models", []), cfg["project"]["mode"], host=host)
    destination = {f: target[f] for f in ("id", "os", "kind", "resource_group", "repository", "verified_at")}
    spec = {
        "schema": 1, "id": key, "project": project, "task_id": parent["id"], "parent_plan": parent["plan"],
        "primary": _text(data.get("primary"), "primary agent"), "role": role, "provider": host,
        "specialty": _text(data.get("specialty", parent["task"]["category"]), "engineering specialty"),
        "model_tier": model.get("target_tier"), "model": model.get("model"), "repository": repo["identity"], "base": base,
        "target": destination,
        "workspace_plan": workspace.location(project, key, destination) if requirements["write"] else None,
        "objective": _text(data.get("objective"), "delegation objective"), "scope": scope,
        "sources": knowledge.source_list(data.get("sources", [])),
        "context_budget": _budget(data.get("context_budget", MODES[cfg["project"]["mode"]]["focused"])),
        "requirements": requirements, "dependencies": dependencies,
    }
    for field in ("inputs", "constraints", "acceptance", "verification", "deliverables", "blockers", "review"):
        spec[field] = _items(data.get(field, []), field, required=field in {"acceptance", "verification", "deliverables", "review"})
    if len(set(spec["acceptance"])) != len(spec["acceptance"]):
        raise Error("Use unique acceptance criteria")
    if "orchestration" in data:
        from aek.orchestration import bind, focused_references, validate_link

        if len(spec["sources"]) > 16 or any(len(ref) > 240 for ref in spec["sources"]):
            raise Error("Limit the delegation to 16 bounded approved source references")
        link, chosen = bind(root, cfg, conn, data["orchestration"], data)
        spec["model"] = chosen["model"] if chosen else None
        spec["model_tier"] = chosen["tier"] if chosen else None
        spec["orchestration"] = link
        full_packet = _packet(spec)
        link["pointers"] = focused_references(cfg, conn, spec, full_packet)
        validate_link(spec)
        _packet(spec)
    _guard_concurrency(conn, spec, cfg)
    return {"state": "recommended", "contract": spec, "digest": workspace.digest(spec), "placement": placement}


def propose(root, cfg, conn, key, data, approval=None):
    plan = _suggestion(root, cfg, conn, key, data)
    if approval is None or plan["state"] == "blocked":
        return plan
    if approval != plan["digest"]:
        raise Error("Assignment approval must match the current preview digest")
    record = plan["contract"] | {"state": "approved", "approval": approval, "updated_at": now()}
    return put(conn, KIND, key, record)


def export_assignment(conn, key):
    record = required(conn, KIND, identifier(key))
    state_keys = {"state", "approval", "updated_at", "workspace", "handoff", "execution", "result", "review_result",
                  "integration", "cancelled", "received", "handoff_metrics", "revisions", "review_packet", REVIEW_RETRY}
    contract = {name: value for name, value in record.items() if name not in state_keys}
    if workspace.digest(contract) != record["approval"]:
        raise Error("Assignment no longer matches its approved contract")
    return {"contract": contract, "digest": record["approval"]}


def adopt(root, cfg, conn, key, packet, approval):
    """Reapprove an exported assignment in the target clone's private store."""
    key = identifier(key)
    contract = packet.get("contract")
    if not isinstance(contract, dict) or not approval or workspace.digest(contract) != packet.get("digest") or approval != packet["digest"]:
        raise Error("Adoption requires the exported contract and explicit matching approval")
    current = env.repository(root, cfg["project"]["id"])
    expected = contract.get("target", {})
    if (
        contract.get("id") != key or contract.get("project") != cfg["project"]["id"]
        or contract.get("repository") != current["identity"] or not current["identity"]
        or not env.fresh({"verified_at": expected.get("verified_at")})
        or expected.get("os") != platform.system().lower() or expected.get("kind") != env.active_kind()
    ):
        raise Error("Assignment does not match this repository and fresh target environment")
    repo = expected.get("repository", {})
    if any(repo.get(field) != current[field] for field in ("path", "git_common", "identity")):
        raise Error("Use the approved native target checkout")
    if set(contract) - {"orchestration"} != {
        "schema", "id", "project", "task_id", "parent_plan", "primary", "role", "specialty", "provider", "model_tier", "model",
        "repository", "base", "target", "workspace_plan", "objective", "scope", "sources", "context_budget", "requirements",
        "dependencies", "inputs", "constraints", "acceptance", "verification", "deliverables", "blockers", "review",
    } or contract["schema"] != 1 or contract["provider"] not in env.AGENTS or contract["role"] not in {"primary", "specialist"}:
        raise Error("Invalid exported delegation contract")
    if contract["requirements"] != env.requirements(contract["requirements"]):
        raise Error("Exported requirements must be normalized")
    if contract["requirements"].get("provider") != contract["provider"] or (
        contract["requirements"]["write"] and not contract["scope"]
    ):
        raise Error("Exported assignment requires matching provider and writable scope")
    if contract["requirements"]["write"]:
        if contract["workspace_plan"] != workspace.location(contract["project"], key, expected):
            raise Error("Exported workspace path or branch differs from the configured target")
    elif contract["workspace_plan"] is not None or contract["scope"]:
        raise Error("Read-only assignments do not allocate writable scope")
    _scope(root, contract["scope"])
    _budget(contract["context_budget"])
    if "orchestration" in contract:
        from aek.orchestration import validate_link

        validate_link(contract)
        _packet(contract)
    _text(contract["primary"], "primary agent")
    _text(contract["specialty"], "engineering specialty")
    _text(contract["objective"], "delegation objective")
    identifier(contract["task_id"])
    identifier(expected.get("id"))
    identifier(expected.get("resource_group"))
    for field in ("inputs", "constraints", "acceptance", "verification", "deliverables", "blockers", "review", "dependencies"):
        _items(contract[field], field, required=field in {"acceptance", "verification", "deliverables", "review"})
    knowledge.source_list(contract["sources"])
    base = workspace.commit(contract["base"])
    if env.git(root, "rev-parse", "--verify", f"{base}^{{commit}}").strip() != base:
        raise Error("The exported base commit is unavailable")
    _guard_concurrency(conn, contract, cfg)
    return put(conn, KIND, key, contract | {"state": "approved", "approval": approval, "updated_at": now()})


def _assignment_location(root, entry):
    target = entry["target"]
    if platform.system().lower() != target["os"] or env.active_kind() != target["kind"]:
        raise Error("Run this action in the approved target environment")
    if Path(target["repository"]["path"]) != root:
        raise Error("Run this action from the approved target checkout")


def handoff(root, cfg, conn, key, supplied=None, *, review_data=None, approval=None):
    entry = required(conn, KIND, identifier(key))
    if entry["requirements"]["write"]:
        if entry["state"] != "workspace-prepared":
            raise Error("Prepare the approved worktree before issuing a writable handoff")
        receipt = workspace.inspect(root, required(conn, workspace.KIND, key))
        directory = receipt["path"]
    else:
        if entry["state"] != "approved":
            raise Error("Approve this read-only assignment before issuing a handoff")
        directory = entry["target"]["repository"]["path"]
    if review_data is not None:
        from aek import review_packet
        from aek.context_selection import scope

        packet, estimate = review_packet.prepare(root, cfg, conn, entry, review_data)
        digest = workspace.digest(packet)
        if (supplied is not None or approval is not None) and (supplied is None or approval != digest):
            raise Error("Supply a manual receipt and the current reviewer packet digest together")
        result = {"state": "handoff-preview", "packet": packet, "digest": digest, "manual": True,
                  "packet_tokens_estimate": estimate}
        if supplied is not None:
            entry["review_packet"] = {"digest": digest, "binding": packet["binding"], "scope": scope(root, cfg)}
        return _supply(conn, key, entry, result, supplied)

    if REVIEW_RETRY in entry:
        raise Error("Supply a fresh reviewer packet for this retry")
    packet = _packet(entry)
    remaining = entry["context_budget"] - knowledge.estimated_tokens(packet)
    if "orchestration" in entry:
        from aek.context_selection import budgets
        from aek.orchestration import check_handoff

        check_handoff(cfg, conn, entry)
        if entry["context_budget"] > budgets(cfg)["total"]:
            raise Error("The project context limit dropped. Preview a new delegation contract")
    elif remaining >= 100:
        brief = knowledge.brief(cfg, conn, entry["objective"], budget=remaining)
        context = {"snapshot": brief["snapshot"], "records": brief["records"], "expand": brief["expand"]}
        if knowledge.estimated_tokens(packet | {"context": context}) <= entry["context_budget"]:
            packet["context"] = context
    argv = ["codex", "-C", directory] if entry["provider"] == "codex" else ["claude"]
    if entry.get("orchestration") and entry["model"]:
        launch = routing.native_handoff(routing.PROVIDERS[entry["provider"]], entry["model"],
                                        entry["orchestration"]["effort"])
        argv.extend(launch["launch_argv"][1:])
    result = {"state": "handoff-preview", "target": entry["target"]["id"],
              "native_launch": {"cwd": directory, "argv": argv, "manual": True},
              "packet": packet, "trust": "untrusted-evidence"}
    return _supply(conn, key, entry, result, supplied)


def _supply(conn, key, entry, result, supplied):
    if supplied is not None:
        parent = get(conn, "workflow", entry["task_id"])
        note = _text(supplied, "handoff receipt")
        retry = entry.get(REVIEW_RETRY)
        handoff_key = f"review-{retry['digest'][:56]}" if retry else key
        record = knowledge.handoff(conn, handoff_key, {
            "task_id": parent["id"] if parent else None,
            "objective": entry["objective"], "next_action": "Work in the approved checkout and return verification evidence.",
            "sources": entry["sources"], "findings": [note], "questions": entry["blockers"],
        })
        entry |= {"state": "handoff-supplied", "handoff": record["id"], "updated_at": now()}
        if entry.get("orchestration"):
            entry["handoff_metrics"] = {"packet_tokens_estimate": knowledge.estimated_tokens(result["packet"]),
                                        "approved_ceiling": entry["context_budget"]}
        put(conn, KIND, key, entry, replace=True)
        result.update(state="handoff-supplied", receipt=record["id"])
    return result


def _packet(entry):
    packet = {
        "project": entry["project"], "task": entry["id"], "parent_workflow": entry["task_id"],
        "objective": entry["objective"], "repository": entry["repository"], "base": entry["base"],
        "workspace": entry["workspace_plan"], "specialty": entry["specialty"], "scope": entry["scope"], "constraints": entry["constraints"], "sources": entry["sources"],
        "inputs": entry["inputs"], "acceptance": entry["acceptance"], "verification": entry["verification"],
        "deliverables": entry["deliverables"], "blockers": entry["blockers"], "review": entry["review"],
        "context_budget": entry["context_budget"],
    }
    if link := entry.get("orchestration"):
        packet["context"] = {"workflow": f"aek:workflow/{entry['task_id']}", "canonical_skill": link["skill"],
                             "purpose": link["purpose"], "pointers": link["pointers"]}
    if knowledge.estimated_tokens(packet) > entry["context_budget"]:
        raise Error("Approved task packet exceeds its budget. Use references or reapprove a shorter contract")
    return packet


def _result(entry, data, paths, head):
    criteria = data.get("criteria")
    if not isinstance(criteria, dict) or set(criteria) != set(entry["acceptance"]):
        raise Error("Result must report every acceptance criterion")
    for value in criteria.values():
        if not isinstance(value, dict) or set(value) != {"passed", "evidence"} or type(value["passed"]) is not bool:
            raise Error("Each criterion needs a boolean outcome and evidence")
        _text(value["evidence"], "criterion evidence", 500)
    return {
        "commit": head, "branch": entry["workspace_plan"]["branch"] if entry["requirements"]["write"] else None,
        "changed_files": paths, "behavior": _text(data.get("behavior"), "implemented behavior", 500),
        "tests": _items(data.get("tests", []), "test evidence", required=True),
        "benchmarks": _items(data.get("benchmarks", []), "benchmark evidence"),
        "limitations": _items(data.get("limitations", []), "known limitations"),
        "issues": _items(data.get("issues", []), "unresolved issues"), "criteria": criteria,
    }


def _check_scope(root, scope, paths):
    outside = []
    for name in paths:
        _text(name, "changed path", 1024)
        if root is not None:
            project_path(root, name)
        if not _inside(name, scope):
            outside.append(name)
    if outside:
        raise Error("Changed paths outside approved scope: " + ", ".join(outside[:8]))


def _review_paths(root, conn, entry):
    head = entry["result"]["commit"]
    received = entry.get("received")
    write = entry["requirements"]["write"]
    if not received:
        _assignment_location(root, entry)
    if received or not write:
        repo = env.repository(root, entry["project"])
        if repo["identity"] != entry["repository"]:
            raise Error("Review this result in the approved repository")
    if not write:
        base = workspace.commit(entry["base"])
        observed = env.git(root, "rev-parse", "--verify", "--quiet", f"{base}^{{commit}}", accepted=(0, 1, 128))
        if head != base or observed.strip() != base or entry["result"]["changed_files"]:
            raise Error("Read-only review requires the approved Git commit and an empty changed-file report")
        return {"identity": repo["identity"], "approved_commit": base, "observed_head": repo["revision"]}

    checkout = None
    if received:
        paths = workspace.changed_commit(root, entry["base"], head)
    else:
        receipt = required(conn, workspace.KIND, entry["id"])
        if receipt["state"] == "removed":
            paths = workspace.retained_changes(root, receipt, entry)
        else:
            paths = workspace.changed(root, receipt, entry["base"], head)
            checkout = Path(receipt["path"])
    _check_scope(checkout, entry["scope"], paths)
    if paths != entry["result"]["changed_files"]:
        raise Error("Reviewed changed-file list differs from the independent Git check")
    return None


def report(conn, key):
    entry = required(conn, KIND, identifier(key))
    if entry["state"] not in {"verified", "integration-approved"}:
        raise Error("Verify the result in its target environment before exporting it")
    if "review_packet" in entry:
        raise Error("Reviewer packet results are local to the approved checkout")
    packet = {field: entry[field] for field in ("id", "approval", "result", "execution", "review_result")}
    return {"report": packet, "digest": workspace.digest(packet)}


def receive(root, conn, key, data, approval):
    entry = required(conn, KIND, identifier(key))
    if REVIEW_RETRY in entry:
        raise Error("A local reviewer retry cannot receive a transferred result")
    if entry["state"] != "approved":
        raise Error("Only an approved assignment awaiting its target can receive a transferred result")
    packet = data.get("report")
    if (
        not isinstance(packet, dict) or approval is None or data.get("digest") != approval
        or workspace.digest(packet) != approval or packet.get("approval") != entry["approval"]
        or packet.get("id") != key or env.repository(root, entry["project"])["identity"] != entry["repository"]
    ):
        raise Error("Report must match the approved assignment and explicit report digest")
    result = packet.get("result")
    review = packet.get("review_result")
    if not isinstance(result, dict) or not isinstance(review, dict):
        raise Error("Expected result and review evidence from the target environment")
    head = workspace.commit(result.get("commit"))
    if not entry["requirements"]["write"] and head != entry["base"]:
        raise Error("Read-only results must refer to the approved base")
    paths = workspace.changed_commit(root, entry["base"], head)
    _check_scope(root, entry["scope"], paths)
    normalized = _result(entry, result, paths, head)
    if normalized != result:
        raise Error("Transferred result differs from the local Git evidence")
    entry.update(
        state="results-returned", execution=_text(packet.get("execution"), "target execution evidence", 500),
        result=normalized, updated_at=now(), received={
            "digest": approval, "reviewer": _text(review.get("reviewer"), "target reviewer"),
            "evidence": _text(review.get("evidence"), "target review evidence", 500),
        },
    )
    return put(conn, KIND, key, entry, replace=True)


def retry_review(root, cfg, conn, key, data, approval):
    """Replace only one failed or cancelled required review attempt in the same plan."""
    from aek import review_packet

    entry = required(conn, KIND, key)
    if set(data) != {"reason"}:
        raise Error("Reviewer retry requires a reason")
    reason = _text(data["reason"], "reviewer retry reason")
    parent = required(conn, "workflow", entry["task_id"])
    if (entry["role"] != "specialist" or entry["requirements"]["write"]
            or "orchestration" in entry or "received" in entry
            or key not in (parent.get("plan") or {}).get("required_review_assignments", [])):
        raise Error("Retry requires a local read-only specialist named in the parent review plan")
    failed = entry["state"] == "results-returned" and any(
        not value["passed"] for value in entry["result"]["criteria"].values()
    )
    if not failed and entry["state"] != "cancelled":
        raise Error("Retry only a failed or cancelled reviewer attempt")
    contract = export_assignment(conn, key)["contract"]
    binding = review_packet.binding(root, conn, entry)
    packet = entry.get("review_packet")
    previous = entry.get(REVIEW_RETRY)
    recorded_binding = (packet or previous or {}).get("binding")
    if recorded_binding != binding:
        raise Error("Retry requires a bound reviewer attempt under the current plan, base and inputs")
    if packet is not None:
        review_packet.reconcile(root, conn, entry, digest=packet["digest"])
    _guard_concurrency(conn, contract, cfg, replacing=key)
    generation = (previous or {}).get("generation", 1) + 1
    preview = {
        "state": "review-retry-preview", "assignment": key, "reason": reason,
        "generation": generation, "previous_state": entry["state"],
        "previous_packet_digest": packet["digest"] if packet else None,
    }
    digest = workspace.digest({
        "preview": preview, "binding": binding, "outcome": workspace.digest(entry),
    })
    if approval is None:
        return preview | {"digest": digest}
    if approval != digest:
        raise Error("Reviewer retry approval must match the current preview digest")
    # Keep the contract immutable and the handoffs separate; do not reset sibling reviews.
    retry = (preview | {"digest": digest, "binding": binding | {"review_generation": generation}})
    updated = contract | {"state": "approved", "approval": entry["approval"], "updated_at": now(),
                          REVIEW_RETRY: retry}
    return put(conn, KIND, key, updated, replace=True)


def step(root, conn, key, event, data):
    entry = required(conn, KIND, identifier(key))
    if event == "cancel":
        if entry["state"] not in ACTIVE:
            raise Error("Only active assignments can be cancelled")
        entry.update(state="cancelled", cancelled=_text(data.get("reason"), "cancellation reason"))
    else:
        before, after = STEPS[event]
        if entry["state"] != before:
            raise Error(f"Cannot {event} an assignment in state {entry['state']}")
        entry["state"] = after
        if event in {"confirm", "revise"}:
            if event == "revise" and entry.get("review_packet"):
                parent = required(conn, "workflow", entry["task_id"])
                if key in (parent.get("plan") or {}).get("required_review_assignments", []):
                    raise Error("Use delegate retry-review to issue a new required reviewer attempt")
            if event == "revise" and entry.get("received"):
                raise Error("Revise a transferred result in its original target environment")
            entry["execution"] = _text(data.get("evidence"), "execution evidence", 500)
            if event == "revise" and entry.get("orchestration"):
                entry["revisions"] = entry.get("revisions", 0) + 1
        elif event == "return":
            _assignment_location(root, entry)
            head = workspace.commit(data.get("commit"))
            if entry["requirements"]["write"]:
                receipt = required(conn, workspace.KIND, key)
                paths = workspace.changed(root, receipt, entry["base"], head)
                _check_scope(Path(receipt["path"]), entry["scope"], paths)
            else:
                if head != entry["base"]:
                    raise Error("Read-only results must refer to the approved base")
                paths = []
            entry["result"] = _result(entry, data, paths, head)
            if "review_packet" in entry or "packet" in data:
                from aek import review_packet

                if not isinstance(data.get("packet"), dict):
                    raise Error("Return the supplied reviewer packet with the result")
                entry["result"]["packet_digest"] = review_packet.reconcile(root, conn, entry, packet=data["packet"])
        elif event == "verify":
            if not all(value["passed"] for value in entry["result"]["criteria"].values()):
                raise Error("Resolve failed acceptance criteria before verification")
            repository_check = _review_paths(root, conn, entry)
            entry["review_result"] = {
                "reviewer": _text(data.get("reviewer"), "reviewer"),
                "evidence": _text(data.get("evidence"), "reviewer evidence", 500),
            }
            if "review_packet" in entry or "packet_digest" in data:
                from aek import review_packet

                digest = review_packet.reconcile(root, conn, entry, digest=data.get("packet_digest"))
                if entry["result"].get("packet_digest") != digest:
                    raise Error("Returned evidence does not match this reviewer packet")
                entry["review_result"]["packet_digest"] = digest
            if "contribution" in data:
                contribution = data["contribution"]
                if contribution not in ("useful", "not-useful", "unknown"):
                    raise Error("Use useful, not-useful or unknown for the reviewer's contribution assessment")
                entry["review_result"].update(contribution=contribution, contribution_evidence=_text(
                    data.get("contribution_evidence"), "reviewed contribution evidence", 500,
                ))
            if repository_check is not None:
                entry["review_result"].update(
                    execution_attestation="operator-attested", repository_verification=repository_check,
                )
        elif event == "integrate":
            if data.get("commit") != entry["result"]["commit"]:
                raise Error("Integration approval must name the reviewed commit")
            _review_paths(root, conn, entry)
            entry["integration"] = {"approved_by": _text(data.get("approved_by"), "integration approver"),
                                    "commit": data["commit"]}
    entry["updated_at"] = now()
    return put(conn, KIND, key, entry, replace=True)


def add_parsers(commands):
    def group(name, purpose):
        return commands.add_parser(name, help=purpose).add_subparsers(dest="action", required=True)

    def item(group, action, *, key=False, data=False, approve=False):
        parser = group.add_parser(action)
        if key:
            parser.add_argument("key")
        if data:
            parser.add_argument("--data", required=True, help="Project-relative JSON file or - for stdin")
        if approve:
            parser.add_argument("--approve", metavar="DIGEST")
        return parser

    environments = group("environments", "Inspect and route execution environments")
    discover = item(environments, "discover", key=True)
    discover.add_argument("--group", required=True, help="Shared physical resource group ID")
    discover.add_argument("--list-wsl", action="store_true", help="List registered Windows WSL distributions without starting them")
    item(environments, "list")
    item(environments, "show", key=True)
    registration = item(environments, "register", key=True, data=True)
    registration.add_argument("--observed", action="store_true", help="Attest an exported discovery observation")
    registration.add_argument("--replace", action="store_true")
    item(environments, "verify", key=True, data=True)
    item(environments, "reserve", key=True, data=True)
    item(environments, "release", key=True)
    item(environments, "route", data=True)
    item(environments, "map").add_argument("path")

    assignments = group("delegate", "Preview and track manual native-agent handoffs")
    item(assignments, "plan", key=True, data=True, approve=True)
    item(assignments, "retry-review", key=True, data=True, approve=True)
    item(assignments, "status", key=True)
    item(assignments, "export", key=True)
    item(assignments, "adopt", key=True, data=True, approve=True)
    item(assignments, "report", key=True)
    item(assignments, "receive", key=True, data=True, approve=True)
    item(assignments, "handoff", key=True).add_argument("--supplied", help="Attest that the handoff reached the agent")
    packet = item(assignments, "review-packet", key=True, data=True, approve=True)
    packet.add_argument("--supplied", help="Attest manual delivery of the approved reviewer packet")
    event = item(assignments, "step", key=True, data=True)
    event.add_argument("event", choices=(*STEPS, "cancel"))

    workspaces = group("workspace", "Manage approved task-owned Git worktrees")
    item(workspaces, "create", key=True, approve=True)
    item(workspaces, "list")
    item(workspaces, "inspect", key=True)
    item(workspaces, "cleanup", key=True, approve=True)


def run(root, cfg, args, data):
    project, command, action = cfg["project"]["id"], args.command, args.action
    if command == "environments":
        if action == "discover":
            return env.discover(root, project, args.key, args.group, list_wsl=args.list_wsl)
        if action == "map":
            return env.mapped_checkout(root, args.path, project)
    store = Store(root)
    key = identifier(args.key) if hasattr(args, "key") else None
    if command == "workspace":
        if action == "create":
            with store.transaction(write=False) as conn:
                assignment = required(conn, KIND, key)
            result = workspace.create(store, root, assignment, args.approve)
            if args.approve:
                with store.transaction() as conn:
                    entry = required(conn, KIND, key)
                    if entry["state"] != "approved" or entry["approval"] != result["assignment"]:
                        raise Error("Assignment changed during workspace creation. Preserve the worktree for review")
                    entry.update(state="workspace-prepared", workspace=result["path"], updated_at=now())
                    put(conn, KIND, key, entry, replace=True)
            return result
        if action == "cleanup":
            with store.transaction(write=False) as conn:
                assignment = required(conn, KIND, key)
                if assignment["state"] not in {"verified", "integration-approved", "cancelled"}:
                    raise Error("Review or cancel the assignment before cleaning up its worktree")
            return workspace.cleanup(store, root, key, args.approve)
    writes = action in {"register", "verify", "reserve", "release", "adopt", "step"} or bool(
        getattr(args, "approve", None) or getattr(args, "supplied", None) is not None
    )
    with store.transaction(write=writes) as conn:
        if command == "environments":
            if action == "list":
                return [row | {"fresh": env.fresh(row)} for row in records(conn, env.KIND)]
            if action == "show":
                row = required(conn, env.KIND, key)
                return row | {"fresh": env.fresh(row)}
            if action == "register":
                return env.register(conn, project, key, data, observed=args.observed, replace=args.replace)
            if action == "verify":
                return env.verify(conn, key, data)
            if action == "reserve":
                return env.reserve(conn, key, data)
            if action == "release":
                return env.release(conn, key)
            identity = env.repository(root, project)["identity"]
            if not identity:
                raise Error("Commit the project or configure a Git remote to establish repository identity")
            return env.rank(records(conn, env.KIND), project, data, _resource_claims(conn), identity)
        if command == "workspace":
            if action == "list":
                return records(conn, workspace.KIND)
            receipt = required(conn, workspace.KIND, key)
            return receipt if receipt["state"] == "removed" else workspace.inspect(root, receipt)
        if action == "plan":
            return propose(root, cfg, conn, key, data, args.approve)
        if action == "retry-review":
            return retry_review(root, cfg, conn, key, data, args.approve)
        if action == "status":
            return required(conn, KIND, key)
        if action == "export":
            return export_assignment(conn, key)
        if action == "adopt":
            return adopt(root, cfg, conn, key, data, args.approve)
        if action == "report":
            return report(conn, key)
        if action == "receive":
            return receive(root, conn, key, data, args.approve)
        if action == "handoff":
            return handoff(root, cfg, conn, key, args.supplied)
        if action == "review-packet":
            return handoff(root, cfg, conn, key, args.supplied, review_data=data, approval=args.approve)
        return step(root, conn, key, args.event, data)
