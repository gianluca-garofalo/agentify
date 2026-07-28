import os
import re

from agentify.memory.secrets import scan_text


def test_no_hardcoded_paths_or_user_info():
    """Audit the repository to ensure no hardcoded absolute user paths, emails,

    or secrets are present in the source files.
    """
    ignore_dirs = {
        ".git",
        ".venv",
        ".pytest_cache",
        "__pycache__",
        "dist",
        "build",
        "node_modules",
    }

    # Match absolute home directory paths but allow generic /home/user and standard CI /home/runner paths
    absolute_user_path_pattern = re.compile(r"/(home|Users)/(?!user\b)(?!runner\b)[A-Za-z0-9._-]+")

    # Match any email patterns
    email_pattern = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b")

    failures = []

    for root, dirs, files in os.walk("."):
        # Prune ignored directories in-place
        dirs[:] = [d for d in dirs if d not in ignore_dirs and not d.startswith(".")]

        for file_name in files:
            file_path = os.path.join(root, file_name)

            # Skip test files and test fixtures for secrets scan (since they contain test mock keys)
            # But we still scan them for hardcoded absolute paths/emails (excluding known generic test cases)!
            is_test_file = "tests/" in file_path or file_name.startswith("test_")

            try:
                with open(file_path, "r", encoding="utf-8", errors="ignore") as file_handle:
                    content = file_handle.read()
            except Exception:
                continue

            # 1. Check for absolute user path leaks (excluding this test file itself)
            if "test_audit.py" not in file_name:
                matches = absolute_user_path_pattern.findall(content)
                if matches:
                    for match in absolute_user_path_pattern.finditer(content):
                        full_match = match.group(0)
                        failures.append(f"Hardcoded absolute user path found in {file_path}: {full_match}")

            # 2. Check for real emails
            if "test_audit.py" not in file_name:
                emails = email_pattern.findall(content)
                if emails:
                    failures.append(f"Potential email leak found in {file_path}: {emails}")

            # 3. Check for secrets/leaks using detect-secrets (excluding test files/fixtures, lock files, results.json)
            is_lock_file = file_name.endswith(".lock") or "lock" in file_name
            if not is_test_file and not is_lock_file and "results.json" not in file_name:
                findings = scan_text(content)
                if findings:
                    failures.append(f"Potential secret leaked in {file_path}: {findings}")

    assert not failures, "\n".join(failures)
