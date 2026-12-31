"""S9 key road on synthetic files only: no network and no live config or credentials."""
import contextlib
import errno
import hashlib
from importlib.machinery import SourceFileLoader
import importlib.util
import io
import json
import os
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace
from unittest.mock import patch


def run():
    module = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="jev-key-") as root:
        t = Path(root)
        cfg = t / "node-one" / "config"
        config = cfg / "regatta"
        config.mkdir(parents=True)
        env = {"HOME": str(t), "REGATTA_CONFIG": str(cfg), "JEV_KEY_LOG": str(t / "key.jsonl"),
               "REGATTA_CLAUDE_HOST": "0", "REGATTA_DRIVE_ROOTS": str(t / "drive"),
               "CLAUDE_CODE_SESSION_ATTENDED": "1"}
        with patch.dict(os.environ, env, clear=True), patch("socket.gethostname", return_value="node-one"):
            spec = importlib.util.spec_from_loader("jev_key_test", SourceFileLoader(
                "jev_key_test", str(module / "bin/jev")))
            j = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(j)
            dest, src = config / "jev.env", config / ".env"
            src.write_text("OTHER=stay\nexport TYPESAFE_API_KEY='qz7k-a'\n")

            def cli(*args):
                out = io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                    rc = j.main(["key", *args])
                return rc, out.getvalue()

            assert cli()[0] == 1 and not dest.exists()
            assert cli("--sync")[0] == 0
            assert dest.read_text() == "TYPESAFE_API_KEY=qz7k-a\n"
            assert stat.S_IMODE(dest.stat().st_mode) == 0o600
            first = dest.stat()
            assert "unchanged" in cli("--sync")[1]
            assert (dest.stat().st_ino, dest.stat().st_mtime_ns) == (first.st_ino, first.st_mtime_ns)
            before_log = Path(env["JEV_KEY_LOG"]).read_bytes()
            assert cli()[0] == cli("--check")[0] == 0
            assert Path(env["JEV_KEY_LOG"]).read_bytes() == before_log  # check writes nothing
            src.write_text("TYPESAFE_API_KEY=qz7k-b\n")
            assert "stale" in cli("--check")[1]  # a terminal compares the vault too
            assert cli("--check", "--from", str(src))[0] == 1
            with patch.dict(os.environ, {"CLAUDE_UNATTENDED": "dispatch"}):
                assert cli("--check", "--from", str(src))[0] == 1
            assert cli("--sync", "--from", str(src))[0] == 0
            assert cli("--check", "--from", str(src))[0] == 0
            dest.chmod(0o644)
            assert cli()[0] == 1
            assert cli("--sync")[0] == 0 and stat.S_IMODE(dest.stat().st_mode) == 0o600

            # Filename-only, dotted and absolute log overrides all append status-only rows.
            override_log = t / "key-status.jsonl"
            cwd = os.getcwd()
            try:
                os.chdir(t)
                for count, spelling in enumerate(("key-status.jsonl", "./key-status.jsonl", str(override_log)), 1):
                    with patch.dict(os.environ, {"JEV_KEY_LOG": spelling}):
                        dest.unlink()
                        assert "synced" in cli("--sync")[1]
                        assert "unchanged" in cli("--sync")[1]
                        assert cli("--sync", "--from", str(t / "missing"))[0] == 1
                        with patch.dict(os.environ, {"CLAUDE_UNATTENDED": "dispatch"}):
                            assert cli("--sync")[0] == 2
                    override_rows = [json.loads(line) for line in override_log.read_text().splitlines()]
                    assert [r["status"] for r in override_rows] == ["synced", "unchanged", "error", "refused"] * count
            finally:
                os.chdir(cwd)

            # Both --from verbs must follow the link before applying its following parent hop.
            store = t / "vault"
            (store / "current").mkdir(parents=True)
            link = cfg / "link"
            link.symlink_to(store / "current", target_is_directory=True)
            decoy = cfg / "keys.env"
            decoy.write_text("TYPESAFE_API_KEY=qz7k-b\n")
            (store / "keys.env").write_text("TYPESAFE_API_KEY=qz7k-c\n")
            source = str(link) + "/../keys.env"
            assert "stale" in cli("--check", "--from", source)[1]
            rc, msg = cli("--sync", "--from", source)
            assert rc == 0 and "synced" in msg
            assert dest.read_text() == "TYPESAFE_API_KEY=qz7k-c\n"
            assert decoy.read_text() == "TYPESAFE_API_KEY=qz7k-b\n"
            assert cli("--check", "--from", source)[0] == 0
            assert cli("--sync")[0] == 0

            # Config paths must read and replace the same physical destination after a link/.. hop.
            alias_root, vault_root = t / "alias", t / "cfg-vault"
            alias_root.mkdir()
            (vault_root / "current").mkdir(parents=True)
            cfg_link = alias_root / "link"
            cfg_link.symlink_to(vault_root / "current", target_is_directory=True)
            physical, decoy_config = vault_root / "cfg" / "regatta", alias_root / "cfg" / "regatta"
            for folder in (physical, decoy_config):
                folder.mkdir(parents=True)
                (folder / ".env").write_text("TYPESAFE_API_KEY=qz7k-b\n")
                (folder / "jev.env").write_text("TYPESAFE_API_KEY=qz7k-b\n")
                (folder / "jev.env").chmod(0o600)
            physical_dest = physical / "jev.env"
            physical_dest.write_text("TYPESAFE_API_KEY=qz7k-a\n")
            decoy_before = (decoy_config / "jev.env").read_bytes()
            replace = os.replace

            def cross_device_replace(tmp, target):
                # Model the alias and vault on separate devices, using real mkstemp and writes.
                if not os.path.samefile(os.path.dirname(tmp), os.path.dirname(target)):
                    raise OSError(errno.EXDEV, "Invalid cross-device link")
                assert stat.S_IMODE(os.stat(tmp).st_mode) == 0o600
                return replace(tmp, target)

            with patch.dict(os.environ, {"REGATTA_CONFIG": str(cfg_link) + "/../cfg",
                                         "JEV_KEY_LOG": str(t / "cfg-key.jsonl")}):
                rc, msg = cli("--check")
                assert rc == 1 and "stale" in msg
                with patch.object(j.os, "replace", side_effect=cross_device_replace):
                    rc, msg = cli("--sync")
                assert rc == 0 and "synced" in msg, msg
                assert physical_dest.read_text() == "TYPESAFE_API_KEY=qz7k-b\n"
                assert stat.S_IMODE(physical_dest.stat().st_mode) == 0o600
                assert (decoy_config / "jev.env").read_bytes() == decoy_before
                assert cli("--check")[0] == 0 and "unchanged" in cli("--sync")[1]
                physical_dest.unlink()
                physical_dest.symlink_to(physical / ".env")
                assert cli("--check")[0] == cli("--sync")[0] == 1
                assert "symlink" in j._read_env_key(j.local_key_path(), local_only=True)[1]
                physical_dest.unlink()
                os.mkfifo(physical_dest)
                assert cli("--check")[0] == cli("--sync")[0] == 1
                assert "not a regular file" in j._read_env_key(j.local_key_path(), local_only=True)[1]

                # After sync, a personal copy must suppress fallback even without the lexical decoy.
                physical_dest.unlink()
                assert cli("--sync")[0] == 0
                for name in (".env", "jev.env"):
                    (decoy_config / name).unlink()
                decoy_config.rmdir()
                decoy_config.parent.rmdir()
                (physical / ".env").unlink()
                fallback = physical / ".env.fallback"
                fallback.write_text("TYPESAFE_API_KEY=qz7k-g\n")
                with patch.object(j, "_read_env_key", wraps=j._read_env_key) as read, \
                        patch.object(j, "_request", return_value=({"models": []}, None)) as request:
                    for spelling in (str(cfg_link) + "/../cfg", str(vault_root / "cfg"),
                                     os.path.relpath(cfg_link) + "/../cfg"):
                        with patch.dict(os.environ, {"REGATTA_CONFIG": spelling}):
                            assert cli("--check")[0] == 0
                            assert j.models() == []
                            assert request.call_args.args[3] == "qz7k-b"
                    # An explicit path through a missing folder names no file, whatever it folds to: the copy still answers.
                    (t / "to-regatta").symlink_to(physical, target_is_directory=True)
                    (t / "to-cfg").symlink_to(physical.parent, target_is_directory=True)
                    for explicit in (str(physical_dest), str(decoy_config / "jev.env"),
                                     str(t / "to-regatta") + "/missing/../jev.env",
                                     str(t / "to-cfg") + "/missing/../regatta/jev.env"):
                        with patch.dict(os.environ, {"JEV_ENV_FILE": explicit}):
                            assert j.models() == [] and request.call_args.args[3] == "qz7k-b"
                            assert read.call_args.kwargs["local_only"] is True
                    assert all(".env.fallback" not in str(c.args[0]) for c in read.call_args_list)

                # A dangling personal copy still exists and must refuse rather than bill the partner.
                physical_dest.unlink()
                physical_dest.symlink_to(physical / "missing")
                with patch.object(j, "_read_env_key", wraps=j._read_env_key) as read, \
                        patch.object(j, "_request") as request:
                    try:
                        j.models()
                        raise AssertionError("dangling local copy must refuse")
                    except j.JevError as e:
                        assert "symlink" in str(e)
                    assert not request.called
                    assert all(".env.fallback" not in str(c.args[0]) for c in read.call_args_list)
                physical_dest.unlink()
                assert cli("--sync", "--from", str(src))[0] == 0

                # Drive classification must inspect the same parent while retaining the .env link.
                key_drive = t / "key-drive"
                key_drive.mkdir()
                rotated = key_drive / "rotated.env"
                rotated.write_text("TYPESAFE_API_KEY=qz7k-c\n")
                (physical / ".env").symlink_to(rotated)
                with patch.dict(os.environ, {"REGATTA_DRIVE_ROOTS": str(key_drive),
                                             "CLAUDE_UNATTENDED": "dispatch"}), \
                        patch.object(j, "_read_env_key", wraps=j._read_env_key) as read, \
                        patch.object(j, "_request", return_value=({"models": []}, None)) as request:
                    assert "not checked" in cli("--check")[1]
                    assert j.models() == [] and request.call_args.args[3] == "qz7k-b"
                    assert all(str(c.args[0]).endswith("/jev.env") for c in read.call_args_list)
                    with patch.dict(os.environ, {"REGATTA_CLAUDE_HOST": "1"}):
                        assert "stale" in cli("--check")[1]
                        assert j.models() == [] and request.call_args.args[3] == "qz7k-c"

            # Every shared unattended marker refuses before reading the source or replacing the copy.
            for marker in (*j.common.UNATTENDED_NAMES, "AUTOFINISH_CALLER_UNATTENDED"):
                with patch.dict(os.environ, {marker: "dispatch"}), patch.object(j, "_read_env_key") as read:
                    assert cli("--sync")[0] == 2, marker
                    assert not read.called, marker
            # No marker is no proof of attendance; a person's terminal, which says nothing, still syncs.
            for attended, tty, refused in (("0", True, True), ("", False, True), ("", True, False), ("1", False, False)):
                with patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ATTENDED": attended}), \
                        patch.object(j.sys, "stdin", SimpleNamespace(isatty=lambda tty=tty: tty)):
                    assert cli("--sync")[0] == (2 if refused else 0), (attended, tty)
            with patch.dict(os.environ, {"CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1"}):
                assert cli("--sync")[0] == 2

            # The rotated file is the one the hint names, or following it would copy the default's key instead.
            other = t / "other keys.env"
            other.write_text("TYPESAFE_API_KEY=qz7k-h\n")
            assert "`jev key --sync --from '%s'`" % other in cli("--check", "--from", str(other))[1]

            # Whatever padding or quotes the source holds, the copy reads back as the source does.
            padded = t / "padded.env"
            for raw in ('"qz7k-h "', "'\"qz7k-h\"'", '" qz7k-h"'):
                padded.write_text("TYPESAFE_API_KEY=%s\n" % raw)
                assert cli("--sync", "--from", str(padded))[0] == 0
                assert dest.read_text() == "TYPESAFE_API_KEY=qz7k-h\n"
                assert cli("--check", "--from", str(padded))[0] == 0
                assert "unchanged" in cli("--sync", "--from", str(padded))[1]
            padded.write_text('TYPESAFE_API_KEY=" "\n')
            assert cli("--sync", "--from", str(padded))[0] == 1
            assert cli("--sync")[0] == 0

            # A source behind a dangling link is absent, not keyless: the default is named, an explicit one fails.
            held = src.read_bytes()
            src.unlink()
            src.symlink_to(t / "not-mounted")
            rc, msg = cli("--check")
            assert rc == 0 and "absent, not compared" in msg, msg
            for verb in ("--check", "--sync"):
                rc, msg = cli(verb, "--from", str(src))
                assert rc == 1 and "does not exist" in msg, msg
            src.unlink()
            src.write_bytes(held)

            # The copy never lands in a cloud drive, wherever on the config path the link into it sits.
            (t / "drive" / "whole" / "regatta").mkdir(parents=True)
            (t / "part").mkdir()
            (t / "part" / "regatta").symlink_to(t / "drive" / "whole" / "regatta", target_is_directory=True)
            (t / "whole").symlink_to(t / "drive" / "whole", target_is_directory=True)
            for spelling in ("part", "whole", "drive/whole"):
                with patch.dict(os.environ, {"REGATTA_CONFIG": str(t / spelling), "JEV_KEY_LOG": str(t / "drive-key.jsonl")}):
                    rc, msg = cli("--sync", "--from", str(src))
                    assert rc == 1 and "cloud drive" in msg, msg
            assert not list((t / "drive").rglob("*jev.env*"))

            # A config path that is not UTF-8 prints under a strict stdout. Asked of the message, so the case runs on
            # a Mac too, whose disk takes no such name.
            strict = io.TextIOWrapper(io.BytesIO(), encoding="utf-8", errors="strict")
            with patch.object(j, "key_sync", return_value=(0, "synced (/c\udcff/jev.env)")), contextlib.redirect_stdout(strict):
                assert j.main(["key", "--sync"]) == 0

            # A relative JEV_ENV_FILE in a removed working directory names no file: the copy still answers.
            gone = t / "gone"
            gone.mkdir()
            cwd = os.getcwd()
            try:
                os.chdir(gone)
                gone.rmdir()
                with patch.dict(os.environ, {"JEV_ENV_FILE": "key.env"}):
                    assert j._key() == "qz7k-b"
            finally:
                os.chdir(cwd)
            unchanged = dest.read_bytes()
            assert cli("--sync", "--from", str(t / "missing"))[0] == 1
            assert cli("--check", "--from", str(t / "missing"))[0] == 1
            src.write_text("OTHER=stay\n")
            assert cli("--sync")[0] == cli("--check")[0] == 1
            assert dest.read_bytes() == unchanged

            # Non-regular destinations never read or overwrite another file, nor block on a FIFO.
            dest.unlink()
            dest.symlink_to(src)
            assert cli()[0] == cli("--sync")[0] == 1
            assert src.read_text() == "OTHER=stay\n"
            dest.unlink()
            os.mkfifo(dest)
            assert cli()[0] == cli("--sync")[0] == 1
            dest.unlink()
            src.write_text("TYPESAFE_API_KEY=qz7k-d\n")
            assert cli("--sync")[0] == 0

            # A failed atomic replacement preserves the old file and removes the private temp.
            src.write_text("TYPESAFE_API_KEY=qz7k-e\n")
            replace = os.replace

            def failed_replace(tmp, target):
                assert stat.S_IMODE(os.stat(tmp).st_mode) == 0o600
                raise PermissionError(errno.EPERM, "fixture refusal")

            with patch.object(j.os, "replace", side_effect=failed_replace):
                assert cli("--sync")[0] == 1
            assert dest.read_text() == "TYPESAFE_API_KEY=qz7k-d\n"
            assert not list(config.glob(".jev.env.*.tmp"))
            assert j.os.replace is replace

            # Drive is skipped only for the default source of an unattended check outside claude-host.
            drive = t / "drive"
            drive.mkdir(exist_ok=True)
            vault = drive / "coding.env"
            vault.write_text("TYPESAFE_API_KEY=qz7k-f\n")
            src.unlink()
            src.symlink_to(vault)
            assert "stale" in cli()[1]
            for attended in ("0", ""):   # no marker, yet nobody there: the check must not open the Drive link either
                with patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ATTENDED": attended}), \
                        patch.object(j.sys, "stdin", None), patch.object(j, "_read_env_key", wraps=j._read_env_key) as read:
                    assert "not checked" in cli()[1]
                    assert [str(c.args[0]) for c in read.call_args_list] == [str(dest)]
                    assert "stale" in cli("--check", "--from", str(src))[1]
            for status in (401, 403, 422):
                for send in (j.models, lambda: j.ask("s", {"q": {"type": "noul", "instructions": "x"}}, source="open")):
                    err = j.JevError("fixture refusal", status)
                    err.attempts = 2
                    with patch.object(j, "_request", side_effect=err), patch.object(j, "_log"):
                        try:
                            send()
                            raise AssertionError("request must refuse")
                        except j.JevError as e:
                            assert e.status == status and e.attempts == 2
                            assert ("jev key --sync" in str(e)) == (status in (401, 403))
                            assert (str(dest) in str(e)) == (status in (401, 403))
                with patch.dict(os.environ, {"REGATTA_CLAUDE_HOST": "1"}), patch.object(j, "_request", side_effect=err):
                    try:
                        j.models()
                        raise AssertionError("vault request must refuse")
                    except j.JevError as e:
                        assert "jev key --sync" not in str(e)
            with patch.dict(os.environ, {"CLAUDE_UNATTENDED": "dispatch"}):
                read_env = j._read_env_key
                with patch.object(j, "_read_env_key", wraps=read_env) as read:
                    assert "not checked" in cli()[1]
                    assert [str(c.args[0]) for c in read.call_args_list] == [str(dest)]
                assert cli("--check", "--from", str(src))[0] == 1
                with patch.dict(os.environ, {"REGATTA_CLAUDE_HOST": "1"}):
                    assert cli()[0] == 1 and j._key() == "qz7k-f"
                dest.write_text("")
                try:
                    j._key()
                    raise AssertionError("empty local copy must refuse")
                except j.JevError as e:
                    assert str(dest) + " holds no TYPESAFE_API_KEY" in str(e)
                    assert str(src) + " unreadable:" in str(e) and "jev key --sync" in str(e)
            with patch.object(j, "_read_env_key", return_value=(None, str(src) + " unreadable: Operation not permitted")):
                try:
                    j._key()
                    raise AssertionError("EPERM must refuse")
                except j.JevError as e:
                    assert "jev key --sync" in str(e)
            src.unlink()
            (config / ".env.fallback").write_text("TYPESAFE_API_KEY=qz7k-g\n")
            with patch.object(j, "_read_env_key", wraps=j._read_env_key) as read:
                try:
                    j._key()
                    raise AssertionError("empty copy must not read the fallback")
                except j.JevError as e:
                    assert "jev key --sync" in str(e)
                    assert all(".env.fallback" not in str(c.args[0]) for c in read.call_args_list)

            # An override with a trailing slash still names its file; one naming an absent copy says so, not "holds no".
            dest.unlink()
            with patch.dict(os.environ, {"JEV_ENV_FILE": str(padded) + "/"}):
                padded.write_text("TYPESAFE_API_KEY=qz7k-h\n")
                assert j._key() == "qz7k-h"
            (config / ".env.fallback").unlink()
            with patch.dict(os.environ, {"JEV_ENV_FILE": str(dest)}):
                try:
                    j._key()
                    raise AssertionError("no key anywhere must refuse")
                except j.JevError as e:
                    assert "holds no" not in str(e) and "jev key --sync --from FILE" in str(e)

            rows = [json.loads(line) for line in Path(env["JEV_KEY_LOG"]).read_text().splitlines()]
            rows += override_rows
            assert {r["status"] for r in rows} == {"synced", "unchanged", "refused", "error"}
            assert all(set(r) <= {"ts", "host", "action", "status", "path", "detail"} for r in rows)
            assert all(r["host"] == "node-one" and r["path"] == str(dest) for r in rows)
            logged = json.dumps(rows)
            assert "TYPESAFE_API_KEY=" not in logged
            assert "one" in logged  # harmless host/path metadata is intentionally present
            for value in ("qz7k-a", "qz7k-b", "qz7k-c", "qz7k-d", "qz7k-e", "qz7k-f", "qz7k-g", "qz7k-h"):
                assert value not in logged and hashlib.sha256(value.encode()).hexdigest() not in logged
    print("ok")


if __name__ == "__main__":
    run()
