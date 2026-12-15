"""Live run mandate, scope checks, approved instruction versions and revocable exceptions."""
from __future__ import annotations

import time
from copy import deepcopy

from . import team_connections as connections, team_context, team_resources as resources
from .team_authority import Rights
from .team_policy import GRADES, JOB_MODES, MANAGE, PRESETS, TOOLS, WRITE, number, require
from .team_protocol import fields, identifier
from .team_store import digest, uid

MODES = ("ask", "repeat")
POLICY = dict(staffing="supervised", edits="ask", tests="disabled", builds="disabled", future=False,
              tools=[], paths=[], writers=[], profiles=[], grades=list(GRADES[1:]), fallbacks={},
              deputies=None, planApproval=False, automatic=False, optimize=False, instructions=[],
              targets={}, efforts={}, resources={}, limits={}, rights={}, comparisons=False, skills=True)


def names(items, domain):
    require(type(items) is list and len(set(items)) == len(items) and set(items) <= set(domain), "teamDecision")
    return items


def rules(values, seats):
    require(type(values) is list and len(values) <= 128, "teamDecision")
    for item in values:
        fields(item, "scope source key value seat")
        require(item["scope"] in team_context.ORDER and
                (item["seat"] in seats if item["scope"] in ("group", "participant", "task")
                 else item["seat"] == ""), "teamRoster")
        for key in ("source", "key", "value"):
            require(type(item[key]) is str and 0 < len(item[key].strip()) <= 2000, "teamText")
    return values


def permissions(data):
    fields(data, "perform assign delegate")
    for ops in data.values():
        names(ops, TOOLS | MANAGE)
    return Rights(*(frozenset(data[k]) for k in ("perform", "assign", "delegate")))


def configure(run, data, project, demo):
    from . import team_management
    from .workspace_files import names as file_names
    fields(data, "", " ".join(POLICY))
    policy = dict(deepcopy(POLICY), **deepcopy(data))
    require(policy["staffing"] in PRESETS and policy["edits"] in MODES and policy["tests"] in JOB_MODES
            and policy["builds"] in JOB_MODES, "teamDecision")
    for k in ("future", "planApproval", "automatic", "optimize", "comparisons", "skills"):
        require(type(policy[k]) is bool, "teamDecision")
    require(policy["deputies"] is None or number(policy["deputies"], 0), "teamAllowance")
    seats = run["seats"]
    delivery = [k for k, s in seats.items() if s["grade"] in GRADES]
    names(policy["writers"], delivery)
    names(policy["tools"], TOOLS)
    names(policy["grades"], GRADES[1:])
    file_names(policy["paths"], empty=True)
    require(not policy["tools"] or (project and policy["paths"]), "wsPaths")
    require(not policy["future"] or policy["profiles"] and policy["grades"], "teamRoster")
    fields(policy["limits"], "", "seats depth reports hires returns")
    for name, value in policy["limits"].items():
        require(value is None or number(value, 0 if name in ("hires", "returns") else 1), "teamAllowance")
    fields(policy["targets"], "", " ".join(delivery))
    for values in policy["targets"].values():
        require(names(values, run["criteria"]), "teamCriteria")
    rules(policy["instructions"], seats)
    require(type(policy["profiles"]) is list and len(set(policy["profiles"])) == len(policy["profiles"]),
            "teamProfile")
    available = {m["profile"] for m in seats.values()} | set(policy["profiles"])
    require(type(policy["efforts"]) is dict and policy["efforts"].keys() <= available, "teamProfile")
    for profile, effort in policy["efforts"].items():
        card = connections.connection(profile, project, demo=demo)
        require((card["provider"] == "openai" or demo) and effort in ("low", "medium", "high"), "teamProfile")
    catalog = {}
    for ident in policy["profiles"]:
        card = connections.connection(ident, project, demo=demo)
        catalog[ident] = dict(signature=card["signature"], model=card["model"], provider=card["provider"],
                              destination=card["destination"], rule=card["rule"], effort=policy["efforts"].get(ident, ""))
    fields(policy["fallbacks"], "", " ".join(delivery))
    for key, values in policy["fallbacks"].items():
        require(key != "S1" and names(values, catalog), "teamRoster")
    fields(policy["rights"], "", " ".join(delivery))
    rights = {}
    for key, entry in policy["rights"].items():
        parsed = permissions(entry)
        require(not (parsed.perform | parsed.assign) - (MANAGE | set(policy["tools"])), "wsDenied")
        require(not (parsed.assign or parsed.perform & MANAGE) or seats[key]["grade"] != "junior", "teamRoster")
        rights[key] = dict(entry, issuer="owner", assignment=seats[key]["assignment"])
    if "S1" not in rights:
        tools = policy["tools"]
        operations = sorted(MANAGE | set(tools))
        rights["S1"] = dict(issuer="owner", assignment=seats["S1"]["assignment"],
                            perform=sorted(MANAGE | (set(tools) if "S1" in policy["writers"] else set())),
                            assign=operations, delegate=operations if policy["staffing"] == "hierarchy" else [])
    for key in policy["writers"]:
        rights.setdefault(key, dict(issuer="owner", assignment=seats[key]["assignment"],
                                    perform=policy["tools"], assign=[], delegate=[]))
    require(policy["deputies"] is None or sum(1 for k,v in rights.items() if k != "S1" and
            (v["assign"] or set(v["perform"]) & MANAGE)) <= policy["deputies"], "teamCapacity")
    resources.configure(run, policy["resources"])
    run.update(mandate=policy, catalog=catalog, grants=rights, exceptions=[], limits=policy["limits"],
               mandateVersion=run.get("mandateVersion", 0) + 1, planConfirmed=False)
    if policy["planApproval"]:
        run["planning"] = True
    team_management.validate(run)
    return dict(policy=policy, catalog=catalog, rights={k: {r: v[r] for r in ("perform", "assign", "delegate")}
                                                      for k, v in rights.items()})


def permitted(run, seat, op, kind="perform"):
    grant = run.get("grants", {}).get(seat)
    if not grant or seat not in run["seats"] or op not in grant[kind]:
        return False
    member = run["seats"][seat]
    if member["assignment"] != grant["assignment"] or member["grade"] not in GRADES:
        return False
    if grant["issuer"] == "owner":
        return True
    parent = member["parent"]
    return (parent == grant["issuer"] and parent != "owner" and
            permitted(run, parent, op, "assign" if kind == "perform" else "delegate"))


def revoke(run, seat):
    for target, grant in list(run.get("grants", {}).items()):
        if grant["issuer"] == seat:
            revoke(run, target)
    run.get("grants", {}).pop(seat, None)
    if run.get("pins", {}).pop(seat, None):
        run["derived"] = True
        run["plan"], run["planConfirmed"] = None, False
    run.get("takeovers", {}).pop(seat, None)
    run.setdefault("guards", {})[seat] = uid()
    for grant in run.get("exceptions", []):
        if seat == grant["seat"]:
            grant["revoked"] = True


def eligible(run, target, card):
    allowed = run.get("catalog", {}).get(target)
    return (allowed and allowed["signature"] == card["signature"] and allowed["rule"] == card["rule"]
            and card["status"] in ("confirm", "ready"))


def effective(run, seat, *, blind=False):
    policy = run.get("mandate", POLICY)
    chain = resources.lineage(run, seat)
    selected = []
    for rule in policy["instructions"]:
        if not rule["seat"] or rule["seat"] == seat or rule["scope"] == "group" and rule["seat"] in chain:
            selected.append(team_context.Rule(**{k: v for k, v in rule.items() if k != "seat"}))
    skills = []
    missing, unavailable = set(), []
    for name, key in run.get("pins", {}).get(seat, {}).items():
        skill = run["library"][key]
        require(not skill["revoked"] and skill["name"] == name, "teamSkill")
        if not set(skill["inputs"]) <= {s["name"] for s in run["sources"]}:
            unavailable.append(key)
            continue
        missing.update(t for t in skill["tools"] if not permitted(run, seat, t))
        skills.append({k: skill[k] for k in ("name", "version", "purpose", "instructions")})
        for k, v in skill["bindings"].items():
            selected.append(team_context.Rule("participant", key, k, v))
    values, conflicts = team_context.instructions(selected)
    return dict(instructions={k: vars(v) for k, v in values.items()}, skills=[] if blind else skills,
                conflicts=[[vars(a), vars(b)] for a, b in conflicts], missing=sorted(missing), unavailable=unavailable)


def check_context(run, seat):
    result = effective(run, seat)
    require(not result["conflicts"], "teamInstruction")
    require(not result["unavailable"], "teamSkill")
    return result


def skill(run, data):
    from .team_reports import text
    fields(data, "name purpose instructions inputs tools bindings")
    name = identifier(data["name"])
    values = data["bindings"]
    require(type(values) is dict and len(values) <= 32, "teamSkill")
    for k, v in values.items():
        identifier(k)
        text(v, 2000)
    names(data["tools"], TOOLS)
    names(data["inputs"], {s["name"] for s in run["sources"]})
    text(data["purpose"], 400)
    text(data["instructions"], 8192)
    library = run.setdefault("library", {})
    number = 1 + max((s["version"] for s in library.values() if s["name"] == name), default=0)
    key = f"{name}@{number}"
    library[key] = dict(data, version=number, scope=run["scope"], revoked=False, digest=digest(data))
    return key


def pin(run, seat, name, version):
    require(seat in run["seats"] and number(version) and run.get("scope"), "teamSkill")
    key = f"{name}@{version}"
    entry = run.get("library", {}).get(key)
    require(entry and not entry["revoked"] and entry["scope"] == run["scope"], "teamSkill")
    run.setdefault("pins", {}).setdefault(seat, {})[name] = key
    check_context(run, seat)


def valid_exception(run, seat, operation, paths, *, controller):
    for item in run.get("exceptions", []):
        if (item["seat"] == seat and item["assignment"] == run["seats"][seat]["assignment"]
                and item["tool"] == operation and not item["revoked"] and item["remaining"] > 0
                and item["controller"] == controller and time.time() < item["expires"]
                and (not item["path"] or set(paths) == {item["path"]})):
            return item


def permit_tool(run, seat, operation, paths, *, controller):
    resources.check_time(run)
    for hold in run.get("toolHolds", {}).values():
        if seat != hold["seat"]:
            continue
        if hold["tool"] and hold["tool"] != operation:
            continue
        if hold["path"] and not any(p == hold["path"] or p.startswith(hold["path"] + "/") for p in paths):
            continue
        raise ValueError("teamHeld")
    if "mandate" not in run:
        return None
    policy = run["mandate"]
    require(set(paths) <= set(policy["paths"]), "wsPaths")
    if operation in ("run_tests", "build"):
        require(policy["tests" if operation == "run_tests" else "builds"] != "disabled", "wsDenied")
    if permitted(run, seat, operation) and (operation not in WRITE or seat in policy["writers"] or
                                            run["seats"][seat].get("commissioned")):
        return None
    exception = valid_exception(run, seat, operation, paths, controller=controller)
    require(exception, "wsDenied")
    return exception


def issue(run, data, controller):
    fields(data, "seat tool path uses seconds")
    seat, op = data["seat"], data["tool"]
    require(run["seats"][seat]["grade"] in GRADES and op in TOOLS and
            number(data["seconds"]) and data["seconds"] <= 86400 and number(data["uses"]), "wsDenied")
    require(not data["path"] or data["path"] in run["mandate"]["paths"], "wsPaths")
    item = dict(id=uid(), seat=seat, assignment=run["seats"][seat]["assignment"], controller=controller,
                tool=op, path=data["path"], remaining=data["uses"], expires=int(time.time())+data["seconds"], revoked=False)
    run["exceptions"].append(item)
    return item


def parallel_writes(run):
    return [a for a in run["attempts"] if a.get("mode") == "workspace" and a.get("copy") and a["status"] == "active"]
