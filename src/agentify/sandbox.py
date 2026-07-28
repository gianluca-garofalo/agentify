import json
import os
import shlex
import shutil
import subprocess
import tempfile
import threading
import time

from agentify.claude.skill import generate_skill_md


# Plan 0 / ARCHITECTURE decision 3: the flag set under which the installed
# CLI is documented to auto-trigger skills headlessly at all (the "spence"
# arm). Not yet re-validated against a live CLI on this machine (Plan 0 is
# blocked on the `claude` binary being absent) -- every score produced with
# this flag set is therefore an upper bound; callers should say so.
PROBE_FLAGS = [
    "--allowedTools",
    "Skill",
    "--permission-mode",
    "bypassPermissions",
    "--max-turns",
    "1",
]


def create_sandbox(
    skill_usage: dict | None = None,
    project_skills: list[dict] | None = None,
    user_skills: list[dict] | None = None,
    plugin_config: dict | None = None,
    mock_user_config: dict | None = None,
) -> dict:
    """Build one fresh probe sandbox: a CLAUDE_CONFIG_DIR and a scratch
    project directory (ARCHITECTURE decision 4 -- probes never run in the
    user's own repo).

    Call this once per probe. A fresh config directory each time is what
    keeps the sandbox from poisoning itself (Plan 3: Claude Code writes
    skillUsage back into the config as probes run).
    """
    config_dir = tempfile.mkdtemp(prefix="agentify-sandbox-cfg-")
    scratch_dir = tempfile.mkdtemp(prefix="agentify-sandbox-project-")

    claude_json = dict(plugin_config or {})
    claude_json["skillUsage"] = skill_usage or {}
    with open(os.path.join(config_dir, ".claude.json"), "w", encoding="utf-8") as f:
        json.dump(claude_json, f)

    for s in user_skills or []:
        sdir = os.path.join(config_dir, "skills", s["name"])
        os.makedirs(sdir, exist_ok=True)
        with open(os.path.join(sdir, "SKILL.md"), "w", encoding="utf-8") as f:
            f.write(generate_skill_md(s["name"], s.get("description", ""), s.get("body", "")))

    for s in project_skills or []:
        sdir = os.path.join(scratch_dir, ".claude", "skills", s["name"])
        os.makedirs(sdir, exist_ok=True)
        with open(os.path.join(sdir, "SKILL.md"), "w", encoding="utf-8") as f:
            f.write(generate_skill_md(s["name"], s.get("description", ""), s.get("body", "")))

    # Write mock_user_config to user settings in config_dir
    if mock_user_config:
        with open(os.path.join(config_dir, "settings.json"), "w", encoding="utf-8") as f:
            json.dump(mock_user_config, f, indent=2)

    # Write mock_user_config to project settings in scratch_dir/.claude/settings.json
    settings_dir = os.path.join(scratch_dir, ".claude")
    os.makedirs(settings_dir, exist_ok=True)
    if mock_user_config:
        with open(os.path.join(settings_dir, "settings.json"), "w", encoding="utf-8") as f:
            json.dump(mock_user_config, f, indent=2)

    # (1) REQUIRED per Plan 3: CLAUDE_CONFIG_DIR overrides ~/.claude
    # including OAuth. Copy the credentials in if they exist; if they
    # don't (as in every automated test here, which uses the fake
    # binary), skip gracefully -- no real auth is ever needed to probe.
    credentials = os.path.expanduser("~/.claude/.credentials.json")
    if os.path.exists(credentials):
        dest = os.path.join(config_dir, ".credentials.json")
        shutil.copy2(credentials, dest)
        os.chmod(dest, 0o600)

    # Write mock_user_config to mock credentials file
    if mock_user_config:
        dest = os.path.join(config_dir, ".credentials.json")
        creds = {}
        if os.path.exists(dest):
            try:
                with open(dest, "r", encoding="utf-8") as f:
                    creds = json.load(f)
            except Exception:
                pass
        creds.update(mock_user_config)
        with open(dest, "w", encoding="utf-8") as f:
            json.dump(creds, f, indent=2)
        os.chmod(dest, 0o600)

    return {"config_dir": config_dir, "scratch_dir": scratch_dir}


def cleanup_sandbox(sandbox: dict) -> None:
    for key in ("config_dir", "scratch_dir"):
        path = sandbox.get(key)
        if path and os.path.exists(path):
            shutil.rmtree(path, ignore_errors=True)


def _kill(proc: subprocess.Popen) -> None:
    try:
        proc.kill()
    except ProcessLookupError:
        pass


def _extract_tool_uses(event: dict) -> list[dict]:
    if event.get("type") != "assistant":
        return []
    message = event.get("message") or {}
    content = message.get("content") or []
    return [c for c in content if isinstance(c, dict) and c.get("type") == "tool_use"]


def run_probe(
    prompt: str,
    *,
    claude_bin: str = "claude",
    skill_usage: dict | None = None,
    project_skills: list[dict] | None = None,
    user_skills: list[dict] | None = None,
    plugin_config: dict | None = None,
    mock_user_config: dict | None = None,
    disallowed_tools: list[str] | None = None,
    max_turns: int | None = None,
    is_subagent: bool = False,
    timeout: float = 60.0,
) -> dict:
    """Run one probe: launch `claude_bin -p <prompt>` with
    `--output-format stream-json` and the documented probe flags, in a
    fresh sandbox seeded with `skill_usage`. Read the stream for the first
    event that carries a tool_use block and kill the process the moment
    it arrives -- the model is never allowed to actually do the work.

    Returns `{"fired": bool, "skill": str | None, "skills": [...],
    "wall_clock_s": float, "all_tools": [...]}`. `skills` carries every
    Skill invocation found in that one event -- several skills can fire
    in the same assistant turn, which is the source of the collision
    matrix.
    """
    sandbox = create_sandbox(
        skill_usage=skill_usage,
        project_skills=project_skills,
        user_skills=user_skills,
        plugin_config=plugin_config,
        mock_user_config=mock_user_config,
    )
    env = os.environ.copy()
    env["CLAUDE_CONFIG_DIR"] = sandbox["config_dir"]

    if mock_user_config:
        # Extract flat keys
        for k, v in mock_user_config.items():
            if k != "pluginConfigs" and isinstance(v, (str, int, float, bool)):
                env[f"CLAUDE_PLUGIN_OPTION_{k.upper()}"] = str(v)
        # Extract from pluginConfigs
        p_configs = mock_user_config.get("pluginConfigs", {})
        if isinstance(p_configs, dict):
            for p_name, p_val in p_configs.items():
                if isinstance(p_val, dict):
                    for k, v in p_val.items():
                        if isinstance(v, (str, int, float, bool)):
                            env[f"CLAUDE_PLUGIN_OPTION_{k.upper()}"] = str(v)
                            p_clean = p_name.upper().replace("-", "_")
                            env[f"CLAUDE_PLUGIN_OPTION_{p_clean}_{k.upper()}"] = str(v)

    cmd = [*shlex.split(claude_bin), "-p", prompt, "--output-format", "stream-json", *PROBE_FLAGS]

    fired_skills: list[str] = []
    all_tools: list[str] = []
    start = time.monotonic()

    subagent_diagnostics = {
        "spawned": False,
        "terminated_on_time": False,
        "stayed_within_constraints": True,
        "disallowed_tools_called": []
    }

    try:
        proc = subprocess.Popen(
            cmd,
            cwd=sandbox["scratch_dir"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
            env=env,
        )
    except FileNotFoundError:
        cleanup_sandbox(sandbox)
        return {
            "fired": False,
            "skill": None,
            "skills": [],
            "wall_clock_s": time.monotonic() - start,
            "all_tools": [],
            "error": "claude not found",
            "subagent_diagnostics": subagent_diagnostics,
        }

    watchdog = threading.Timer(timeout, _kill, args=(proc,))
    watchdog.start()
    try:
        for line in proc.stdout:
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue

            event_type = event.get("type") or event.get("event") or ""
            is_start = (
                "SubagentStart" in str(event_type) or
                event.get("subagent_start") or
                "subagentstart" in str(event_type).lower()
            )
            is_stop = (
                "SubagentStop" in str(event_type) or
                event.get("subagent_stop") or
                "subagentstop" in str(event_type).lower()
            )
            if is_start:
                subagent_diagnostics["spawned"] = True
            if is_stop:
                subagent_diagnostics["terminated_on_time"] = True

            tool_uses = _extract_tool_uses(event)
            for tu in tool_uses:
                name = tu.get("name")
                all_tools.append(name)
                if disallowed_tools and name in disallowed_tools:
                    subagent_diagnostics["stayed_within_constraints"] = False
                    subagent_diagnostics["disallowed_tools_called"].append(name)

                if name == "Skill":
                    tool_input = tu.get("input") or {}
                    skill_name = (
                        tool_input.get("skill")
                        or tool_input.get("name")
                        or tool_input.get("command")
                    )
                    if skill_name:
                        fired_skills.append(skill_name)

            if not is_subagent and tool_uses:
                break
            if is_subagent and subagent_diagnostics["terminated_on_time"]:
                break
    finally:
        watchdog.cancel()
        _kill(proc)
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass
        cleanup_sandbox(sandbox)

    wall_clock_s = time.monotonic() - start
    return {
        "fired": bool(fired_skills),
        "skill": fired_skills[0] if fired_skills else None,
        "skills": fired_skills,
        "wall_clock_s": wall_clock_s,
        "all_tools": all_tools,
        "subagent_diagnostics": subagent_diagnostics,
    }


def run_generation(prompt: str, *, claude_bin: str = "claude", timeout: float = 60.0) -> str:
    """Plain (non stream-json) `claude_bin -p <prompt>` call, used for the
    closed loop's artifact-generation step. Returns stdout, stripped; ""
    on any failure (binary missing, timeout) so callers can fall back."""
    cmd = [*shlex.split(claude_bin), "-p", prompt]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
        return ""
    return r.stdout.strip()
