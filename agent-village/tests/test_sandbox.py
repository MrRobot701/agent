from __future__ import annotations

import sys
from pathlib import Path

from villager.core.context import RunContext
from villager.core.tools.builtins import (
    glob_handler,
    list_dir_handler,
    read_file_handler,
    run_shell_handler,
    write_file_handler,
)


def _sandbox_context(*, sandbox_dir: Path, allow_shell: bool) -> RunContext:
    return RunContext(
        run_id="r",
        profile="local",
        cwd=sandbox_dir,
        max_steps=1,
        debug=False,
        timeout_s=10,
        max_output_chars=10_000,
        sandbox=True,
        allow_run_shell=allow_shell,
    )


def test_sandbox_read_write_stays_within_root(tmp_path: Path) -> None:
    sandbox_dir = tmp_path / "sandbox"
    sandbox_dir.mkdir()

    outside = tmp_path / "outside.txt"
    outside.write_text("no", encoding="utf-8")

    inside = sandbox_dir / "inside.txt"
    inside.write_text("yes", encoding="utf-8")

    ctx = _sandbox_context(sandbox_dir=sandbox_dir, allow_shell=False)

    res_ok = read_file_handler(ctx, {"path": "inside.txt"})
    assert res_ok.ok
    assert res_ok.output == "yes"

    res_escape = read_file_handler(ctx, {"path": "../outside.txt"})
    assert not res_escape.ok
    assert res_escape.error == "path is outside sandbox"

    res_abs = read_file_handler(ctx, {"path": str(outside)})
    assert not res_abs.ok
    assert res_abs.error == "path is outside sandbox"

    res_write = write_file_handler(ctx, {"path": "new.txt", "content": "ok"})
    assert res_write.ok
    assert (sandbox_dir / "new.txt").read_text(encoding="utf-8") == "ok"

    res_write_escape = write_file_handler(ctx, {"path": "../bad.txt", "content": "no"})
    assert not res_write_escape.ok
    assert res_write_escape.error == "path is outside sandbox"
    assert not (tmp_path / "bad.txt").exists()


def test_sandbox_list_dir_and_glob_are_restricted(tmp_path: Path) -> None:
    sandbox_dir = tmp_path / "sandbox"
    sandbox_dir.mkdir()

    (sandbox_dir / "a.txt").write_text("a", encoding="utf-8")
    (tmp_path / "outside.txt").write_text("o", encoding="utf-8")

    ctx = _sandbox_context(sandbox_dir=sandbox_dir, allow_shell=False)

    res_ls = list_dir_handler(ctx, {"path": "."})
    assert res_ls.ok
    assert "a.txt" in res_ls.output

    res_ls_escape = list_dir_handler(ctx, {"path": ".."})
    assert not res_ls_escape.ok
    assert res_ls_escape.error == "path is outside sandbox"

    res_glob = glob_handler(ctx, {"base": ".", "pattern": "**/*.txt"})
    assert res_glob.ok
    assert "a.txt" in res_glob.output.splitlines()
    assert "outside.txt" not in res_glob.output

    res_glob_escape = glob_handler(ctx, {"base": "..", "pattern": "**/*.txt"})
    assert not res_glob_escape.ok
    assert res_glob_escape.error == "path is outside sandbox"

    res_glob_pattern_escape = glob_handler(ctx, {"base": ".", "pattern": "../outside.txt"})
    assert res_glob_pattern_escape.ok
    assert res_glob_pattern_escape.output.strip() == ""


def test_sandbox_run_shell_disabled_by_default(tmp_path: Path) -> None:
    sandbox_dir = tmp_path / "sandbox"
    sandbox_dir.mkdir()
    ctx = _sandbox_context(sandbox_dir=sandbox_dir, allow_shell=False)

    res = run_shell_handler(ctx, {"cmd": [sys.executable, "-c", "print('hi')"]})
    assert not res.ok
    assert res.error == "run_shell is disabled in sandbox mode"


def test_sandbox_run_shell_allows_list_commands_when_enabled(tmp_path: Path) -> None:
    sandbox_dir = tmp_path / "sandbox"
    sandbox_dir.mkdir()
    ctx = _sandbox_context(sandbox_dir=sandbox_dir, allow_shell=True)

    res_str = run_shell_handler(ctx, {"command": "echo hi"})
    assert not res_str.ok
    assert res_str.error == "sandbox requires cmd as a list (no shell string)"

    script = (
        "from pathlib import Path; "
        "Path('created.txt').write_text('ok', encoding='utf-8'); "
        "print('done')"
    )
    cmd = [sys.executable, "-c", script]
    res = run_shell_handler(ctx, {"cmd": cmd})
    assert res.ok
    assert "exit_code: 0" in res.output
    assert (sandbox_dir / "created.txt").read_text(encoding="utf-8") == "ok"
