import os
import shlex
import shutil
import subprocess
import tempfile


def create_sandbox(
    skill_usage: dict | None = None,
    project_skills: list[dict] | None = None,
    user_skills: list[dict] | None = None,
    plugin_config: dict | None = None,
) -> str:
    tmpdir = tempfile.mkdtemp(prefix="agentify-sandbox-")
    claude_dir = os.path.join(tmpdir, ".claude")
    os.makedirs(claude_dir, exist_ok=True)
    claude_json = {"skillUsage": skill_usage or {}}
    with open(os.path.join(tmpdir, ".claude.json"), "w", encoding="utf-8") as f:
        import json
        json.dump(claude_json, f)
    if project_skills:
        for s in project_skills:
            sdir = os.path.join(claude_dir, "skills", s["name"])
            os.makedirs(sdir, exist_ok=True)
            with open(os.path.join(sdir, "SKILL.md"), "w", encoding="utf-8") as f:
                f.write(s.get("body", ""))
    credentials = os.path.expanduser("~/.claude/.credentials.json")
    if os.path.exists(credentials):
        shutil.copy2(credentials, os.path.join(tmpdir, ".credentials.json"))
        os.chmod(os.path.join(tmpdir, ".credentials.json"), 0o600)
    return tmpdir


def cleanup_sandbox(tmpdir: str) -> None:
    if os.path.exists(tmpdir):
        shutil.rmtree(tmpdir, ignore_errors=True)


def run_probe(
    prompt: str,
    sandbox_dir: str,
    flags: str = "",
    timeout: int = 60,
) -> dict:
    env = os.environ.copy()
    env["CLAUDE_CONFIG_DIR"] = sandbox_dir
    cmd = f"claude -p {shlex.quote(prompt)} --output-format stream-json {flags}"
    try:
        r = subprocess.run(
            cmd,
            shell=True,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=env,
        )
        return {"exit_code": r.returncode, "stdout": r.stdout, "stderr": r.stderr}
    except subprocess.TimeoutExpired:
        return {"exit_code": -1, "error": "timeout"}
    except FileNotFoundError:
        return {"exit_code": -1, "error": "claude not found"}
