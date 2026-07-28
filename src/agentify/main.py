import argparse
import json
import os
import sys

import frontmatter

from agentify.census.inventory import (
    compute_listing_budget_rank,
    enumerate_native_flags,
    enumerate_plugin_agents,
    enumerate_plugin_commands,
    enumerate_plugin_hooks,
    enumerate_plugin_skills,
    enumerate_project_agents,
    enumerate_project_commands,
    enumerate_project_skills,
    enumerate_skill_overrides,
    enumerate_user_agents,
    enumerate_user_commands,
    enumerate_user_skills,
    read_settings_precedence,
    enumerate_plugin_lsps,
    enumerate_plugin_monitors,
    enumerate_plugin_themes,
    enumerate_plugin_user_configs,
)
from agentify.census.report import build_census, render_list, render_status_text, status_json
from agentify.census.usage import load_skill_usage, merge_skill_usage
from agentify.transcripts import (
    collect_attributions,
    get_coverage_window,
    collect_sessions,
)
from agentify.trigger import run_trigger_test


# The agentify source checkout itself (this repo). A6: exclusion must
# never target the project actually under census -- it may only ever
# strip agentify's own dev-session noise out of a shared, machine-wide
# corpus. When the project under analysis *is* this checkout, there is
# nothing to exclude at all.
_AGENTIFY_REPO_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..")
)


def dev_session_exclude_cwd(project_dir: str) -> str | None:
    if os.path.abspath(project_dir) == _AGENTIFY_REPO_ROOT:
        return None
    return _AGENTIFY_REPO_ROOT


def _populate_inventory_memory(project_dir: str, inputs: dict) -> None:
    """C2c-4: cache native flags/builtins/plugins into memory/inventory/ so
    `suggest` can dedupe against what already exists natively instead of
    re-discovering it (or re-proposing it) every run."""
    from agentify.memory.store import write_inventory_entry

    sources = [{"session": "", "line": 0}]
    native = inputs.get("native") or {}
    flags = native.get("flags") or []
    slash_commands = native.get("slash_commands") or []
    if flags or slash_commands:
        write_inventory_entry(
            project_dir,
            "native-cli",
            "Native CLI flags: " + ", ".join(flags) + "\n"
            "Native slash commands: " + ", ".join(slash_commands),
            sources=sources,
        )

    for skill in inputs.get("all_skills", []):
        if skill.get("source") == "builtin":
            write_inventory_entry(
                project_dir,
                f"builtin-{skill['name']}",
                f"Builtin skill `{skill['name']}`: {skill.get('description', '')}",
                sources=sources,
            )

    for skill in inputs.get("plugin_skills", []):
        write_inventory_entry(
            project_dir,
            f"plugin-skill-{skill['name']}",
            f"Plugin skill `{skill['name']}` from plugin {skill.get('plugin')}",
            sources=sources,
        )

    for cmd in inputs.get("plugin_commands", []):
        write_inventory_entry(
            project_dir,
            f"plugin-command-{cmd['name']}",
            f"Plugin command `{cmd['name']}` from plugin {cmd.get('plugin')}",
            sources=sources,
        )

    for agent in inputs.get("plugin_agents", []):
        write_inventory_entry(
            project_dir,
            f"plugin-agent-{agent['name']}",
            f"Plugin agent `{agent['name']}` from plugin {agent.get('plugin')}",
            sources=sources,
        )


def _read_skill_md(path: str) -> tuple[str, str] | None:
    try:
        post = frontmatter.load(path)
    except (OSError, ValueError, UnicodeDecodeError):
        return None
    return str(post.get("description", "") or ""), post.content.strip()


def load_new_skill_target(path_or_name: str) -> dict | None:
    """C2c-1: resolve `--new PATH` to a real skill target by reading the
    SKILL.md at PATH (a skill directory or a SKILL.md file directly),
    parsing frontmatter description + body. Returns None when
    `path_or_name` is not an on-disk skill -- callers then fall back to
    treating it as a bare name (resolved via census, or a bare stub)."""
    candidate = path_or_name
    if os.path.isdir(candidate):
        candidate = os.path.join(candidate, "SKILL.md")
    if not os.path.isfile(candidate):
        return None
    parsed = _read_skill_md(candidate)
    if parsed is None:
        return None
    description, body = parsed
    name = os.path.basename(os.path.dirname(os.path.abspath(candidate)))
    return {
        "name": name,
        "source": "new",
        "description": description,
        "body": body,
        "path": candidate,
        "plugin": None,
    }


def _collect_skill_inputs(project_dir: str, corpus_root: str) -> dict:
    exclude = dev_session_exclude_cwd(project_dir)

    settings = read_settings_precedence(project_dir)
    native = enumerate_native_flags()
    project_skills = enumerate_project_skills(project_dir)
    user_skills = enumerate_user_skills()
    plugin_skills = enumerate_plugin_skills(settings)
    project_agents = enumerate_project_agents(project_dir)
    user_agents = enumerate_user_agents()
    plugin_agents = enumerate_plugin_agents(settings)
    project_commands = enumerate_project_commands(project_dir)
    user_commands = enumerate_user_commands()
    plugin_commands = enumerate_plugin_commands(settings)
    plugin_hooks = enumerate_plugin_hooks(settings)
    plugin_lsps = enumerate_plugin_lsps(settings)
    plugin_monitors = enumerate_plugin_monitors(settings)
    plugin_themes = enumerate_plugin_themes(settings)
    plugin_user_configs = enumerate_plugin_user_configs(settings)
    overrides = enumerate_skill_overrides(settings)
    coverage = get_coverage_window(corpus_root, exclude)
    attributions = collect_attributions(corpus_root, exclude)
    sessions = collect_sessions(corpus_root, exclude)
    raw_usage = load_skill_usage()
    all_skills = project_skills + user_skills + plugin_skills
    all_skill_names = [s["name"] for s in all_skills]
    merged_usage = merge_skill_usage(raw_usage, all_skill_names)
    budget = compute_listing_budget_rank(all_skills, merged_usage)

    inputs_for_memory = {
        "native": native,
        "all_skills": all_skills,
        "plugin_skills": plugin_skills,
        "plugin_commands": plugin_commands,
        "plugin_agents": plugin_agents,
    }
    _populate_inventory_memory(project_dir, inputs_for_memory)

    return {
        "settings": settings,
        "native": native,
        "project_skills": project_skills,
        "user_skills": user_skills,
        "plugin_skills": plugin_skills,
        "all_skills": all_skills,
        "project_agents": project_agents,
        "user_agents": user_agents,
        "plugin_agents": plugin_agents,
        "project_commands": project_commands,
        "user_commands": user_commands,
        "plugin_commands": plugin_commands,
        "plugin_hooks": plugin_hooks,
        "plugin_lsps": plugin_lsps,
        "plugin_monitors": plugin_monitors,
        "plugin_themes": plugin_themes,
        "plugin_user_configs": plugin_user_configs,
        "overrides": overrides,
        "coverage": coverage,
        "attributions": attributions,
        "sessions": sessions,
        "merged_usage": merged_usage,
        "budget": budget,
    }


def _build_census(project_dir: str, corpus_root: str):
    inputs = _collect_skill_inputs(project_dir, corpus_root)
    warnings = []
    if not inputs["project_skills"] and not inputs["user_skills"] and not inputs["plugin_skills"]:
        warnings.append("No skills found")
    return build_census(
        project_dir=project_dir,
        corpus_root=corpus_root,
        transcript_attributions=inputs["attributions"],
        coverage=inputs["coverage"],
        merged_usage=inputs["merged_usage"],
        skill_overrides=inputs["overrides"],
        native=inputs["native"],
        project_skills=inputs["project_skills"],
        user_skills=inputs["user_skills"],
        plugin_skills=inputs["plugin_skills"],
        project_agents=inputs["project_agents"],
        user_agents=inputs["user_agents"],
        plugin_agents=inputs["plugin_agents"],
        project_commands=inputs["project_commands"],
        user_commands=inputs["user_commands"],
        plugin_commands=inputs["plugin_commands"],
        plugin_hooks=inputs["plugin_hooks"],
        plugin_lsps=inputs["plugin_lsps"],
        plugin_monitors=inputs["plugin_monitors"],
        plugin_themes=inputs["plugin_themes"],
        plugin_user_configs=inputs["plugin_user_configs"],
        budget=inputs["budget"],
        warnings=warnings,
        exclude_cwd=dev_session_exclude_cwd(project_dir),
        sessions=inputs["sessions"],
    )


def cmd_status(args) -> None:
    project_dir = getattr(args, "project_dir", None) or os.getcwd()
    corpus_root = getattr(args, "corpus", None) or os.path.expanduser(
        "~/.claude/projects"
    )
    census = _build_census(project_dir, corpus_root)
    if args.json:
        print(status_json(census))
    else:
        print(render_status_text(census, team=getattr(args, "team", False)))


def _render_dry_run(result: dict) -> str:
    lines = ["Dry run -- no probes launched, claude was never invoked."]
    if result["passive_answered"]:
        lines.append(
            "Answered by transcripts already (skip): " + ", ".join(result["passive_answered"])
        )
    if result["state_skipped"]:
        lines.append(
            "State-triggered, not testable by a prompt (skip): "
            + ", ".join(result["state_skipped"])
        )
    if result["would_probe"]:
        lines.append("Would probe: " + ", ".join(result["would_probe"]))
    else:
        lines.append("Would probe: (nothing left to test)")
    lines.append(
        f"Estimated wall clock: {result['estimated_wall_clock_s']}s "
        f"for {result['probe_count']} probe(s)"
    )
    lines.append(result["upper_bound_caveat"])
    for w in result["warnings"]:
        lines.append(f"WARNING: {w}")
    return "\n".join(lines)


def _render_live_run(result: dict) -> str:
    lines = [f"Control arm clean: {result['control_clean']}"]
    if result["passive_answered"]:
        lines.append("Already answered by transcripts: " + ", ".join(result["passive_answered"]))
    if result["state_skipped"]:
        lines.append("State-triggered, not tested: " + ", ".join(result["state_skipped"]))
    if result["dropped"]:
        lines.append("Dropped by --max-runs/--budget-minutes: " + ", ".join(result["dropped"]))

    lines.append("")
    lines.append("COLLISION MATRIX (skill probed -> skills that fired)")
    if not result["collision_matrix"]:
        lines.append("  (no probes run)")
    for name, fired in result["collision_matrix"].items():
        lines.append(f"  {name}: {', '.join(fired) if fired else '(nothing fired)'}")

    lines.append("")
    lines.append("RESULTS")
    for name, diagnosis in result["diagnoses"].items():
        cohort = result["cohort_fires"].get(name, 0)
        solo = result["solo_fires"].get(name)
        solo_part = f", solo={solo}" if solo is not None else ""
        lines.append(
            f"  {name}: cohort_fired={bool(cohort)}{solo_part} -- {diagnosis['diagnosis']}"
            + (f" ({diagnosis['fix']})" if diagnosis.get("fix") else "")
        )
    for w in result["warnings"]:
        lines.append(f"WARNING: {w}")
    return "\n".join(lines)


def cmd_test(args) -> None:
    project_dir = getattr(args, "project_dir", None) or os.getcwd()
    corpus_root = getattr(args, "corpus", None) or os.path.expanduser(
        "~/.claude/projects"
    )
    inputs = _collect_skill_inputs(project_dir, corpus_root)
    all_skills = inputs["all_skills"]
    all_agents = inputs["project_agents"] + inputs["user_agents"] + inputs["plugin_agents"]

    if getattr(args, "scope", "all") == "project":
        all_skills = [s for s in all_skills if s.get("source") == "project"]
        all_agents = [a for a in all_agents if a.get("source") == "project"]

    from agentify.memory.vocab import mine_vocabulary

    mine_vocabulary(inputs["sessions"], project_dir)

    requested = set(getattr(args, "skills", None) or [])
    new_arg = getattr(args, "new", None)
    new_target = None
    if new_arg:
        new_target = load_new_skill_target(new_arg)
        requested.add(new_target["name"] if new_target else new_arg)

    all_targets = all_skills + all_agents
    if getattr(args, "all", False) or not requested:
        targets = list(all_targets)
    else:
        targets = [s for s in all_targets if s["name"] in requested]
        known = {s["name"] for s in targets}
        if new_target and new_target["name"] not in known:
            targets.append(new_target)
            known.add(new_target["name"])
        for name in requested - known:
            targets.append(
                {"name": name, "source": "new", "description": "", "path": None, "plugin": None}
            )

    claude_bin = os.environ.get("AGENTIFY_CLAUDE_BIN", "claude")
    result = run_trigger_test(
        skills=targets,
        attributions=inputs["attributions"],
        usage=inputs["merged_usage"],
        sessions=inputs["sessions"],
        dry_run=args.dry_run,
        max_runs=args.max_runs,
        budget_minutes=args.budget_minutes,
        claude_bin=claude_bin,
        project_dir=project_dir,
    )
    if args.json:
        print(json.dumps(result, indent=2))
    elif result["dry_run"]:
        print(_render_dry_run(result))
    else:
        print(_render_live_run(result))


def cmd_suggest(args) -> None:
    project_dir = getattr(args, "project_dir", None) or os.getcwd()
    corpus_root = getattr(args, "corpus", None) or os.path.expanduser(
        "~/.claude/projects"
    )
    from agentify.suggest import suggest_main

    result = suggest_main(
        corpus_root, project_dir, json_output=getattr(args, "json", False)
    )
    if args.json:
        print(json.dumps(result, indent=2))
        if result.get("offline"):
            sys.exit(1)
    elif result.get("offline"):
        print(
            "Analysis unavailable -- claude binary not found/failed: "
            + str(result.get("offline_reason", "unknown error"))
        )
        sys.exit(1)
    else:
        print(f"Analysis: {result.get('openers_count', 0)} openers, "
              f"{result.get('proposals_count', 0)} previous proposals")


def _render_fix_result(skill_name: str, result: dict) -> str:
    lines = [f"Closed-loop fix for `{skill_name}`"]
    if result.get("refused"):
        lines.append(f"REFUSED: {result.get('reason')}")
        return "\n".join(lines)
    lines.append(f"pass: {result['pass']}, delivered: {result['delivered']}")
    lines.append(f"attempts: {result.get('attempts')}")
    lines.append(f"clean fires: {result['clean_fires']}/{result['n']}")
    diagnosis = result.get("diagnosis") or {}
    if diagnosis.get("diagnosis"):
        lines.append(f"diagnosis: {diagnosis['diagnosis']}")
    if result.get("fallback"):
        fb = result["fallback"]
        lines.append(f"FALLBACK: {fb['recommendation']}")
        lines.append(f"  reason: {fb['reason']}")
    if result.get("skill_overrides_suggestion"):
        lines.append(
            "Suggest freeing listing budget via skillOverrides on: "
            + ", ".join(result["skill_overrides_suggestion"])
        )
    lines.append(f"fallback_rate: {result.get('fallback_rate')}")
    lines.append(f"generate_vs_hint: {result.get('generate_vs_hint')}")
    return "\n".join(lines)


def cmd_fix(args) -> None:
    project_dir = getattr(args, "project_dir", None) or os.getcwd()
    corpus_root = getattr(args, "corpus", None) or os.path.expanduser(
        "~/.claude/projects"
    )
    from agentify.loop import run_closed_loop
    from agentify.memory.store import write_suppression_entry
    from agentify.memory.vocab import load_vocabulary
    from agentify.suggest import collect_openers

    skill_name = args.skill
    inputs = _collect_skill_inputs(project_dir, corpus_root)
    exclude = dev_session_exclude_cwd(project_dir)

    evidence_messages = list(load_vocabulary(project_dir, skill_name))
    if not evidence_messages:
        evidence_messages = [
            o["text"] for o in collect_openers(corpus_root, exclude)
        ]

    existing = next((s for s in inputs["all_skills"] if s["name"] == skill_name), None)
    existing_firing_mode = existing.get("firing_mode") if existing else None

    claude_bin = os.environ.get("AGENTIFY_CLAUDE_BIN", "claude")
    result = run_closed_loop(
        skill_name,
        evidence_messages,
        project_dir,
        corpus_root,
        max_retries=getattr(args, "max_retries", 3) or 3,
        claude_bin=claude_bin,
        raw_skill_usage=inputs["merged_usage"],
        existing_firing_mode=existing_firing_mode,
    )

    if result.get("skill_overrides_suggestion"):
        write_suppression_entry(
            project_dir,
            f"{skill_name}-listing-budget",
            f"Skill `{skill_name}` was demoted by the listing budget during "
            "`agentify fix`.\nSuggested skillOverrides suppression "
            "candidates (lowest usage first): "
            + ", ".join(result["skill_overrides_suggestion"]),
            sources=[{"session": "", "line": 0}],
            skill=skill_name,
            override={
                "skillOverrides": {
                    c: False for c in result["skill_overrides_suggestion"]
                }
            },
            reason="listing budget exceeded; free space for the new/edited skill",
        )

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(_render_fix_result(skill_name, result))


def cmd_memory(args) -> None:
    project_dir = getattr(args, "project_dir", None) or os.getcwd()
    from agentify.memory.store import list_entries, ensure_dirs, rebuild_index
    from agentify.memory.lint import lint

    subcmd = getattr(args, "lint", None)
    if subcmd == "lint":
        errors = lint(project_dir, fix=getattr(args, "fix", False))
        if errors:
            for e in errors:
                print(f"  - {e}")
            sys.exit(2)
        print("Memory is clean")
    else:
        ensure_dirs(project_dir)
        rebuild_index(project_dir)
        entries = list_entries(project_dir)
        print(f"Memory: {len(entries)} entries")


def cmd_lint(args) -> None:
    plugin_path = getattr(args, "plugin", None) or getattr(args, "project_dir", None) or os.getcwd()
    from agentify.plugin_lint import lint_plugin
    errors = lint_plugin(plugin_path)
    if errors:
        for e in errors:
            print(f"  - {e}")
        sys.exit(3)
    print("Plugin is clean")


def cmd_list(args) -> None:
    project_dir = getattr(args, "project_dir", None) or os.getcwd()
    corpus_root = getattr(args, "corpus", None) or os.path.expanduser(
        "~/.claude/projects"
    )
    census = _build_census(project_dir, corpus_root)
    print(render_list(census))


def _pulse_scope(args) -> str:
    # ARCH decision 12: default to "local" (.claude/settings.local.json,
    # never committed) -- a committed project-scope SessionStart hook
    # errors on teammates' machines that don't have agentify installed.
    if getattr(args, "user", False):
        return "user"
    if getattr(args, "project", False):
        return "project"
    return "local"


def cmd_enable(args) -> None:
    project_dir = getattr(args, "project_dir", None) or os.getcwd()
    from agentify.pulse import install_pulse_hook

    print(install_pulse_hook(scope=_pulse_scope(args), project_dir=project_dir))


def cmd_disable(args) -> None:
    project_dir = getattr(args, "project_dir", None) or os.getcwd()
    from agentify.pulse import uninstall_pulse_hook

    print(uninstall_pulse_hook(scope=_pulse_scope(args), project_dir=project_dir))


def cmd_pulse(args) -> None:
    project_dir = getattr(args, "project_dir", None) or os.getcwd()
    from agentify.pulse import run_pulse
    msg = run_pulse(project_dir, scope=getattr(args, "scope", "all"))
    if msg:
        print(msg)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Tests whether your Claude Code skills actually fire, and fixes the ones that don't"
    )
    parser.add_argument("--verbose", "-v", action="store_true")
    parser.add_argument(
        "--project-dir",
        default=None,
        help="Project directory (default: cwd)",
    )
    parser.add_argument("--corpus", default=None, help="Transcript root override")

    # Define a sub-parent parser so subcommand parsers also accept global flags without overriding parsed values
    sub_parent = argparse.ArgumentParser(add_help=False)
    sub_parent.add_argument("--verbose", "-v", action="store_true", default=argparse.SUPPRESS)
    sub_parent.add_argument(
        "--project-dir",
        default=argparse.SUPPRESS,
        help="Project directory (default: cwd)",
    )
    sub_parent.add_argument("--corpus", default=argparse.SUPPRESS, help="Transcript root override")

    sub = parser.add_subparsers(dest="command", required=True)

    status_p = sub.add_parser(
        "status", parents=[sub_parent], help="Census: inventory skills, agents, plugins, and usage"
    )
    status_p.add_argument("--json", action="store_true")
    status_p.add_argument("--team", action="store_true")

    test_p = sub.add_parser("test", parents=[sub_parent], help="Trigger test: probe whether skills fire")
    test_p.add_argument("skills", nargs="*")
    test_p.add_argument("--new")
    test_p.add_argument("--all", action="store_true")
    test_p.add_argument("--dry-run", action="store_true")
    test_p.add_argument("--max-runs", type=int)
    test_p.add_argument("--budget-minutes", type=int)
    test_p.add_argument("--json", action="store_true")
    test_p.add_argument(
        "--scope",
        choices=["all", "project"],
        default="all",
        help="all (default): include host user/plugin skills; project: project skills only",
    )

    suggest_p = sub.add_parser("suggest", parents=[sub_parent], help="Suggest new skills from your history")
    suggest_p.add_argument("--json", action="store_true")

    memory_p = sub.add_parser("memory", parents=[sub_parent], help="Manage agentify's memory")
    memory_p.add_argument("lint", nargs="?", help="Lint memory entries")
    memory_p.add_argument("--fix", action="store_true")

    sub.add_parser("list", parents=[sub_parent], help="List commands and skills")

    lint_p = sub.add_parser(
        "lint", parents=[sub_parent], help="Lint plugin configuration and structure"
    )
    lint_p.add_argument("--plugin", default=None, help="Path to plugin directory to lint (default: current directory)")

    enable_p = sub.add_parser(
        "enable", parents=[sub_parent], help="Enable the session-start pulse (default scope: local, uncommitted)"
    )
    enable_p.add_argument("--user", action="store_true")
    enable_p.add_argument("--project", action="store_true")
    enable_p.add_argument("--local", action="store_true")

    disable_p = sub.add_parser("disable", parents=[sub_parent], help="Disable the session-start pulse")
    disable_p.add_argument("--user", action="store_true")
    disable_p.add_argument("--project", action="store_true")
    disable_p.add_argument("--local", action="store_true")

    pulse_p = sub.add_parser("pulse", parents=[sub_parent], help="SessionStart hook — free, fast, one line")
    pulse_p.add_argument(
        "--scope",
        choices=["all", "project"],
        default="all",
        help="all (default): snapshot host user/plugin skills too; project: project skills only",
    )

    fix_p = sub.add_parser("fix", parents=[sub_parent], help="Closed loop: generate, test, and deliver a skill")
    fix_p.add_argument("skill")
    fix_p.add_argument("--max-retries", type=int, default=3)
    fix_p.add_argument("--json", action="store_true")

    args = parser.parse_args()

    dispatch = {
        "status": cmd_status,
        "test": cmd_test,
        "suggest": cmd_suggest,
        "memory": cmd_memory,
        "list": cmd_list,
        "enable": cmd_enable,
        "disable": cmd_disable,
        "pulse": cmd_pulse,
        "fix": cmd_fix,
        "lint": cmd_lint,
    }
    dispatch[args.command](args)


if __name__ == "__main__":
    main()
