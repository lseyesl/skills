"""Explicit isolated CLI checks. Never treat retrieval or self-report as tool execution."""

import argparse
import json
import os
from pathlib import Path
import shutil
import tempfile

from agent_benchmark import ROOT, PRIVATE_PARTS, clean_environment, execute, sandbox_command, write

CASES = {
    "film": (
        "从分镜开始，做一条四秒的三维动画短片。新建可换装的Q版人物，在原地看向飞来的纸飞机，"
        "再向它挥手两次。渲染为无声 MP4，保留 Blender 工程，重开检查脚滑、遮脸和节奏，记录问题。",
        ["film-directing", "blender-python-modeling", "continuous-action", "animation-principles"],
    ),
    "review": (
        "只审查以下表演节奏与收势，不制作动画。24fps，第1帧抬手，第2帧放手，第3帧切走。",
        ["animation-principles"],
    ),
    "board": ("只写一个小木偶向纸飞机招手的分镜，不要建模或渲染。", ["film-directing"]),
}


def inspect_trace(path):
    commands = []
    for line in path.read_text().splitlines():
        event = json.loads(line)
        item = event.get("item", {})
        if (
            event.get("type") == "item.completed"
            and item.get("type") == "command_execution"
            and item.get("exit_code") == 0
        ):
            commands.append(item["command"])
    return commands


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("case", choices=CASES)
    p.add_argument("--timeout", type=int, default=1200)
    a = p.parse_args()
    work = ROOT / "evals/runs"
    work.mkdir(exist_ok=True, parents=True)
    run = Path(tempfile.mkdtemp(prefix="film-" + a.case + "-", dir=work))
    print(run, flush=True)
    task = run / "task"
    (task / "inputs").mkdir(parents=True)
    dest = task / ".agents/skills"
    for name in json.loads((ROOT / "skills.json").read_text())["skills"]:
        if not (dest / name).exists():
            shutil.copytree(
                ROOT / "skills" / name,
                dest / name,
                ignore=shutil.ignore_patterns(*PRIVATE_PARTS, "test_*.py"),
            )
    prompt, expected = CASES[a.case]
    with tempfile.TemporaryDirectory(dir=run) as home:

        def call(command, log, timeout, prompt=None):
            return execute(
                sandbox_command(task, home, command, [run]),
                ROOT,
                run / log,
                timeout,
                prompt,
                clean_environment(),
            )

        if (
            not shutil.which("bwrap")
            or call(
                [
                    "/bin/sh",
                    "-ec",
                    'test -r .agents/skills/film-directing/SKILL.md && test ! -w .agents/skills && test ! -e "$1/skills.json"',
                    "probe",
                    str(ROOT),
                ],
                "probe",
                10,
            )["returncode"]
        ):
            write(run / "result.json", dict(status="blocked", stage="isolation"))
            return 2
        auth = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")) / "auth.json"
        if not auth.is_file() or not shutil.which("codex"):
            write(run / "result.json", dict(status="blocked", stage="cli-login"))
            return 2
        shutil.copyfile(auth, Path(home) / "auth.json").chmod(0o600)
        result = call(
            [
                "codex",
                "exec",
                "--ignore-user-config",
                "--ignore-rules",
                "--ephemeral",
                "--skip-git-repo-check",
                "--json",
                "--sandbox",
                "workspace-write",
                "-C",
                "/workspace/task",
                "-",
            ],
            "trajectory",
            a.timeout,
            prompt,
        )
    if result["returncode"]:
        write(run / "result.json", dict(status="blocked", stage="execution", execution=result))
        return 2
    commands = inspect_trace(run / "trajectory.stdout")
    hits = {s: [i for i, c in enumerate(commands) if s + "/SKILL.md" in c] for s in expected}
    artifacts = [
        p.relative_to(task).as_posix()
        for p in task.rglob("*")
        if p.is_file()
        and not p.is_symlink()
        and ".agents" not in p.parts
        and p.suffix.lower() in (".blend", ".mp4")
        and p.stat().st_size
    ]
    write(
        run / "result.json",
        dict(
            status="needs_review",
            expected=expected,
            command_mentions=hits,
            artifacts=artifacts,
            execution=result,
        ),
    )
    # Mentions can come from a search. Inspect actual command output and media separately.
    if not all(hits.values()):
        return 1
    if a.case == "film":
        return int(not all(any(f.lower().endswith(ext) for f in artifacts) for ext in (".blend", ".mp4")))
    return int(bool(artifacts))


if __name__ == "__main__":
    raise SystemExit(main())
