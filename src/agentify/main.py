import argparse
import sys


def cmd_status(_args) -> None:
    print("not implemented yet — see plans/02-census.md")
    sys.exit(1)


def cmd_test(_args) -> None:
    print("not implemented yet — see plans/03-trigger-test.md")
    sys.exit(1)


def cmd_suggest(_args) -> None:
    print("not implemented yet — see plans/04-suggest.md")
    sys.exit(1)


def cmd_memory(_args) -> None:
    print("not implemented yet — see plans/06-memory.md")
    sys.exit(1)


def cmd_list(_args) -> None:
    print("not implemented yet — see plans/07-docs.md")
    sys.exit(1)


def cmd_enable(_args) -> None:
    print("not implemented yet — see plans/06-memory.md")
    sys.exit(1)


def cmd_disable(_args) -> None:
    print("not implemented yet — see plans/06-memory.md")
    sys.exit(1)


def cmd_pulse(_args) -> None:
    print("not implemented yet — see ARCHITECTURE.md")
    sys.exit(1)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Tests whether your Claude Code skills actually fire, and fixes the ones that don't"
    )
    parser.add_argument("--verbose", "-v", action="store_true")

    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("status", help="Census: inventory skills, agents, plugins, and usage")
    test_p = sub.add_parser("test", help="Trigger test: probe whether skills fire")
    test_p.add_argument("skills", nargs="*", help="Skills to test")
    test_p.add_argument("--new", help="Test an uncommitted skill from PATH")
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

    sub.add_parser("enable", help="Enable the session-start pulse")
    enable_p = sub.add_parser("enable", help="Enable the session-start pulse")
    enable_p.add_argument("--user", action="store_true")
    enable_p.add_argument("--project", action="store_true")

    sub.add_parser("disable", help="Disable the session-start pulse")

    sub.add_parser("pulse", help="SessionStart hook — free, fast, one line")

    args = parser.parse_args()
    # TODO: wire up --verbose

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
