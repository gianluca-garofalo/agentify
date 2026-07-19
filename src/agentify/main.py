import argparse
import os
import sys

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
)
from agentify.census.report import build_census, render_status_text, status_json
from agentify.census.usage import load_skill_usage, merge_skill_usage
from agentify.transcripts import (
    collect_attributions,
    get_coverage_window,
    collect_sessions,
)


def cmd_status(args) -> None:
    project_dir = getattr(args, "project_dir", None) or os.getcwd()
    corpus_root = getattr(args, "corpus", None) or os.path.expanduser(
        "~/.claude/projects"
    )
    exclude = os.path.abspath(project_dir)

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
    overrides = enumerate_skill_overrides(settings)
    coverage = get_coverage_window(corpus_root, exclude)
    attributions = collect_attributions(corpus_root, exclude)
    sessions = collect_sessions(corpus_root, exclude)
    raw_usage = load_skill_usage()
    all_skill_names = [s["name"] for s in project_skills + user_skills + plugin_skills]
    merged_usage = merge_skill_usage(raw_usage, all_skill_names)
    budget = compute_listing_budget_rank(
        project_skills + user_skills + plugin_skills,
        merged_usage,
    )
    warnings = []
    if not project_skills and not user_skills and not plugin_skills:
        warnings.append("No skills found")
    census = build_census(
        project_dir=project_dir,
        corpus_root=corpus_root,
        transcript_attributions=attributions,
        coverage=coverage,
        merged_usage=merged_usage,
        skill_overrides=overrides,
        native=native,
        project_skills=project_skills,
        user_skills=user_skills,
        plugin_skills=plugin_skills,
        project_agents=project_agents,
        user_agents=user_agents,
        plugin_agents=plugin_agents,
        project_commands=project_commands,
        user_commands=user_commands,
        plugin_commands=plugin_commands,
        plugin_hooks=plugin_hooks,
        budget=budget,
        warnings=warnings,
        exclude_cwd=exclude,
        sessions=sessions,
    )
    if args.json:
        print(status_json(census))
    else:
        print(render_status_text(census))


def cmd_test(_args) -> None:
    print("not implemented yet — see plans/03-trigger-test.md")
    sys.exit(1)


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
        import json
        print(json.dumps(result, indent=2))
    else:
        print(f"Analysis: {result.get('openers_count', 0)} openers, "
              f"{result.get('proposals_count', 0)} previous proposals")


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


def cmd_list(_args) -> None:
    print("not implemented yet — see plans/07-docs.md")
    sys.exit(1)


def cmd_enable(_args) -> None:
    print("not implemented yet — see plans/06-memory.md")
    sys.exit(1)


def cmd_disable(_args) -> None:
    print("not implemented yet — see plans/06-memory.md")
    sys.exit(1)


def cmd_pulse(args) -> None:
    project_dir = getattr(args, "project_dir", None) or os.getcwd()
    from agentify.pulse import run_pulse
    msg = run_pulse(project_dir)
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

    sub = parser.add_subparsers(dest="command", required=True)

    status_p = sub.add_parser("status", help="Census: inventory skills, agents, plugins, and usage")
    status_p.add_argument("--json", action="store_true")
    status_p.add_argument("--team", action="store_true")

    test_p = sub.add_parser("test", help="Trigger test: probe whether skills fire")
    test_p.add_argument("skills", nargs="*")
    test_p.add_argument("--new")
    test_p.add_argument("--all", action="store_true")
    test_p.add_argument("--dry-run", action="store_true")
    test_p.add_argument("--max-runs", type=int)
    test_p.add_argument("--budget-minutes", type=int)
    test_p.add_argument("--json", action="store_true")

    suggest_p = sub.add_parser("suggest", help="Suggest new skills from your history")
    suggest_p.add_argument("--json", action="store_true")

    memory_p = sub.add_parser("memory", help="Manage agentify's memory")
    memory_p.add_argument("lint", nargs="?", help="Lint memory entries")
    memory_p.add_argument("--fix", action="store_true")

    sub.add_parser("list", help="List commands and skills")

    enable_p = sub.add_parser("enable", help="Enable the session-start pulse")
    enable_p.add_argument("--user", action="store_true")
    enable_p.add_argument("--project", action="store_true")

    sub.add_parser("disable", help="Disable the session-start pulse")
    sub.add_parser("pulse", help="SessionStart hook — free, fast, one line")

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
    }
    dispatch[args.command](args)


if __name__ == "__main__":
    main()
