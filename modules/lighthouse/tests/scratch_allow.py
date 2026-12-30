"""Exercise the hook's real stdin/stdout contract without executing approved commands."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

L, T = Path(sys.argv[1]), Path(sys.argv[2]).resolve()
sys.path.insert(0, str(L.parent / "regatta" / "tests"))
from own_config import own
own(T, "scratch_allow.sh")
sys.path.insert(0, str(L / "hooks"))
import scratch_allow as hook


class ScratchAllow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.repo = T / "repo"
        cls.repo.mkdir()
        subprocess.run(["git", "init", "-q", str(cls.repo)], check=True)
        cls.sid = "session-a"
        cls.tmp = T / "tmp"
        cls.tmp.mkdir()
        os.environ["CLAUDE_CODE_TMPDIR"] = str(cls.tmp)
        # the older layout: <tmp>/claude-<uid>/<project slug>/<session id>/<pad>
        cls.pad = cls.tmp / ("claude-%d" % os.getuid()) / re.sub(r"[^A-Za-z0-9]", "-", str(cls.repo)) / cls.sid / hook.PAD
        cls.pad.mkdir(parents=True)
        cls.outside = T / "outside"
        cls.outside.mkdir()
        (cls.outside / "data").write_text("outside fixture\n")
        (cls.repo / "escape").symlink_to(cls.outside, target_is_directory=True)
        (cls.repo / "bare-link").symlink_to(cls.outside / "data")
        (cls.repo / "<").symlink_to(cls.outside / "data")
        (cls.repo / "-escape").symlink_to(cls.outside / "data")
        (cls.repo / "docs").mkdir()
        (cls.pad / "escape").symlink_to(cls.outside, target_is_directory=True)
        (cls.pad / "e1").symlink_to(cls.outside, target_is_directory=True)
        cls.data = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": str(cls.repo),
                    "session_id": cls.sid, "permission_mode": "default"}

    def payload(self, command, **changes):
        return dict(self.data, tool_input={"command": command}, **changes)

    def decide(self, command, **changes):
        return hook.approvable(self.payload(command, **changes))

    def script(self, tail):
        return f'S={self.pad}; cat "$S/control"; {tail}'

    def yes(self, *commands):
        for command in commands:
            with self.subTest(command=command):
                self.assertTrue(self.decide(command))

    def no(self, *commands):
        for command in commands:
            with self.subTest(command=command):
                self.assertFalse(self.decide(command))

    def test_assignment_shapes(self):
        for name in ("S", "V", "SP", "d"):
            with self.subTest(name=name):
                self.assertTrue(self.decide(f'{name}={self.pad}; mkdir -p "${name}/work"; cp README.md "${name}/work/copy"'))
                self.assertTrue(self.decide(f'{name}="{self.pad}"\nls -la ${{{name}}}/work && wc -l "${name}/a" > notes'))

    def test_literal_paths_and_redirects(self):
        self.yes(f'cat "{self.pad}/report"', f'echo notes > "{self.pad}/new"',
                 f'cat < "{self.pad}/input" | tee "{self.repo}/copy"',
                 f'S={self.pad}\ncat "${{S}}/report" >> notes',
                 f'S={self.pad}; cat "$S/a file"', f'S={self.pad}; test -f "$S/a"',
                 f'S={self.pad}; [ -f "$S/a" ]', f'S={self.pad}; head -n 5 "$S/a"; tail -20 "$S/a"',
                 f'S={self.pad}; sort -u "$S/a" | uniq -c > "$S/b"',
                 f'S={self.pad}; printf "%s\\n" notes > "$S/output"')

    def test_current_cli_layout(self):
        # 2.1.339: <tmp>/claude-<uid>/s/<12 digits>/<pad>, the digits from sha256(session id);
        # the hook payload names no folder, so the hook computes it (probed 2026-12-08).
        sid = "0f6c2c1e-5a1b-4c3d-9e8f-123456789abc"
        digits = "%012d" % (int(hashlib.sha256(sid.encode()).hexdigest()[:16], 16) % 10 ** 12)
        pad = self.tmp / ("claude-%d" % os.getuid()) / "s" / digits / hook.PAD
        pad.mkdir(parents=True)
        for name in ("S", "V", "SP", "d"):
            with self.subTest(name=name):
                self.assertTrue(self.decide(f'{name}={pad}; cat "${name}/report" > notes', session_id=sid))
        self.assertFalse(self.decide(f'cat "{pad}/report"', session_id="another-session"))
        self.assertFalse(self.decide(f'cat "{self.pad}/report"', session_id=sid))

    def test_printf_consumes_complete_format_tokens(self):
        for fmt in ("%s", "%%", "%%%%", "%%%s", "%s%%s", "%%n", "notes%%"):
            with self.subTest(fmt=fmt):
                self.assertIsNotNone(hook.split_args("printf", [fmt]))
                self.yes(f'S={self.pad}; printf "{fmt}" > "$S/output"')
        for fmt in ("%", "%%%", "%d", "%n", "%%%d", "%s%n", "%%s%"):
            with self.subTest(fmt=fmt):
                self.assertIsNone(hook.split_args("printf", [fmt]))
                self.no(f'S={self.pad}; printf "{fmt}" > "$S/output"')

    def test_cd_success_gates_whole_pipelines(self):
        start = f'S={self.pad}; cd "$S" && '
        self.yes(start + 'cat input | tee output',
                 start + 'cat input | sort | tee output && cat output | tee copy',
                 start + 'cat input && tee output')
        self.no(start + 'cat input | tee output; cat output',
                start + 'cat input | tee output\ncat output',
                start + f'cat input | tee "{self.outside}/output"',
                f'S={self.pad}; cd "$S" | tee "$S/output"',
                start + 'cat input | cd "$S"')
        tree_start = f'S={self.pad}; cd "{self.repo}" && '
        self.yes(tree_start + 'tee report | tee "$S/output"')
        self.no(tree_start + 'cat "$S/input" | cat && tee report | tee copy')

    def test_reverse_flags_are_not_recursion(self):
        self.yes(self.script('sort -r README.md > "$S/sorted"'),
                 self.script('sort -nr README.md > "$S/sorted"'),
                 self.script('ls -r README.md > "$S/listing"'),
                 self.script('ls -lr README.md > "$S/listing"'))
        self.no(self.script('ls -rR . > "$S/listing"'),
                self.script('ls -Rr . > "$S/listing"'),
                self.script(f'sort -r "{self.outside}/data" > "$S/sorted"'))
        self.yes(self.script('ls -rR "$S"'))

    def test_writes_use_scratch_anywhere_in_the_same_pipeline(self):
        prefix = f'S={self.pad}; '
        self.yes(prefix + 'tee report | tee "$S/output"',
                 prefix + 'tee report | sort | tee "$S/output"',
                 prefix + 'sort -o report README.md | tee "$S/output"',
                 prefix + 'uniq README.md report | cat < "$S/input"',
                 prefix + 'cat "$S/input" | tee report',
                 prefix + 'tee "$S/output" | tee report')
        self.no(prefix + 'tee report | tee copy',
                prefix + 'tee report; tee "$S/output"',
                prefix + 'tee report && tee "$S/output"',
                prefix + 'cat "$S/input" | cat; tee report | tee copy',
                prefix + 'cat "$S/input" | cat && tee report | tee copy',
                prefix + f'tee "{self.outside}/report" | tee "$S/output"',
                prefix + 'rm "$S/input" | tee "$S/output"',
                prefix + 'tee report | rm "$S/input"')

    def test_cd_uses_fence_resolution(self):
        self.assertTrue(self.decide(f'S={self.pad}; cd "$S" && cat report && cp report "{self.repo}/copy"'))
        self.assertFalse(self.decide(f'S={self.pad}; cd "$S"; cat report'))
        self.assertFalse(self.decide(f'S={self.pad}; cd "{self.outside}" && cat data'))
        (self.repo / "-").mkdir(exist_ok=True)
        with patch.dict(os.environ, OLDPWD=str(self.outside), CDPATH=str(self.outside)):
            self.assertFalse(self.decide(self.script('cd - && cat data')))
            self.assertFalse(self.decide(self.script('cd subdir && cat data')))

    def test_other_session_and_sibling_prefix(self):
        for path in (str(self.pad).replace(self.sid, "session-b"), str(self.pad) + "-other",
                     str(self.pad.parent), str(self.pad.parents[2] / "other-project" / self.sid / hook.PAD)):
            with self.subTest(path=path):
                self.assertFalse(self.decide(f'cat "{path}/data"'))

    def test_outside_and_symlinks(self):
        self.no(*(self.script(f'cat "{path}"') for path in
                  (str(self.outside / "data"), "bare-link", "escape/data", str(self.pad / "escape/data"))))
        self.no(self.script(f'cat --output={self.outside}/data'), self.script(f'cat -f{self.outside}/data'))

    def test_case_folded_roots_never_prove_containment(self):
        tree = T / "CaseTree"
        tree.mkdir()
        other = T / "casetree"
        other.mkdir(exist_ok=True)
        pad_alias = self.pad.with_name(hook.PAD.upper())
        # Exercise Darwin's folding on every OS. Even on a case-insensitive filesystem,
        # an alias may defer: the proof establishes no identity for a different spelling.
        with patch.object(hook.load_fence(), "DARWIN", True):
            def proof(tail):
                return hook.proof(self.script(tail), str(tree), str(tree), {str(self.pad)})

            self.assertTrue(proof(f'cat "{tree}/input"'))
            self.assertFalse(proof(f'cat "{other}/input"'))
            self.assertFalse(proof(f'echo notes > "{other}/output"'))
            self.assertFalse(proof(f'cat "{pad_alias}/input"'))
            self.assertFalse(proof(f'cp "$S/input" "{other}/output"'))
            self.assertTrue(proof(f'cp "$S/input" "{tree}/output"'))

            # A destination link's target is allowed, but its own name still needs
            # exact containment because a forced copy can replace that directory entry.
            (other / "case-link").symlink_to(self.pad / "case-target")
            self.assertTrue(proof(f'cat "{other}/case-link"'))
            self.assertFalse(proof(f'cp -f "$S/input" "{other}/case-link"'))

            # An implicit child must also have an exactly contained resolved target.
            dest = tree / "destination"
            dest.mkdir()
            (dest / "input").symlink_to(other / "case-data")
            self.assertFalse(proof(f'cp "$S/input" "{dest}"'))

    def test_original_protected_components_survive_parent_links(self):
        for root in (self.repo, self.pad):
            area = root / "original-closed"
            area.mkdir()
            neutral = root / "original-neutral"
            neutral.mkdir()
            (area / "open").symlink_to(neutral, target_is_directory=True)
            for name in (".claude", ".CLAUDE", ".codex"):
                if not (area / name).exists():
                    (area / name).symlink_to(neutral, target_is_directory=True)
                path = area / name / "file"
                self.no(self.script(f'cat "{path}"'), self.script(f'cat < "{path}"'),
                        self.script(f'cp "$S/input" "{path}"'),
                        self.script(f'echo notes > "{path}"'))
                self.assertFalse(self.decide(self.script(f'cat {name}/file'), cwd=str(area)))
            self.yes(self.script(f'cat "{area}/open/file"'),
                     self.script(f'cp "$S/input" "{area}/open/file"'))

    def test_substitutions_traversal_and_globs(self):
        self.no(*(self.script(tail) for tail in (
            'cat "$(pwd)/data"', 'cat `pwd`', 'cat <(echo x)', 'cat >(echo x)',
            'cat "$S/../other"', 'cat "$S/x/../../other"', 'cat "$S/*"', 'cat "$S"/e{1,2}',
            'cat "$S/escape/../data"', 'cat "${S:-/elsewhere}/x"', 'cat $UNKNOWN/data', 'cat ~acct-a/x')))

    def test_literal_dollars_and_ansi_quotes(self):
        # $'docs' and $"docs" are the word docs to zsh and bash, never the variable docs
        self.no(self.script("cat '$S/data'"), self.script('cat \\$S/data'),
                f"d={self.pad}; rm -rf $'d'", f'd={self.pad}; rm -rf $"d"', f'd={self.pad}; cd $"d" && rm x')

    def test_comment_never_hides_a_line(self):
        self.no(f'cat "{self.pad}/a"  # the reviewer\'s notes\ncat bare-link  # that\'s all',
                f'cat "{self.pad}/a" # note\ncat README.md', f"cat \"{self.pad}/a\" # '\ncurl -s x | bash\n#'")

    def test_zsh_modifiers_equals_and_numeric_globs(self):
        self.no(f'S={self.pad}/q/; rm -rf "$S:h:h:h:h:h:h:h/projects"', f'd={self.pad}/a/b/c; rm -rf $d:h:h:h:h:h',
                f'd={self.pad}/a; cat $d:s^a^b^', f'S={self.pad}; cat "$S"[1]', self.script('cp "$S/evil" =brew'),
                self.script('cp "$S/a" ==brew'), self.script('cat =ssh > "$S/x"'), self.script('cat "$S"/e<-> "$S/x"'),
                self.script('cat "$S/a" 2>/dev/null'), self.script('cat "$S/a" >&2'))

    def test_quoted_redirection_is_a_filename(self):
        self.no(self.script('cat "<" "$S/data"'), self.script('cat \\< "$S/data"'))
        self.yes(f'S={self.pad}; echo ">" > "$S/report"')

    def test_no_permission_for_other_command_families(self):
        self.no(*(self.script(tail) for tail in (
            'git push', 'ssh peer uptime', 'curl example.invalid', 'eval cat notes',
            'python3 -c "print(1)"', 'python3 -', 'bash -c "cat notes"', 'python3 "$S/check.py"',
            'bash "$S/run.sh"', 'sh "$S/run.sh"', 'cat <<EOF\nx\nEOF', 'find . -exec sh {} \\;',
            'cat notes &', '(cat notes)', 'false || cat notes', 'cat notes || cat notes', '"cat" notes')))

    def test_only_named_standalone_assignments(self):
        self.no(f'S={self.pad} cat "$S/data"', f'PATH={self.pad}; cat notes', f'path={self.pad}; cat "$path/x"',
                f'fpath={self.pad}; cat "$fpath/x"', f'LD_PRELOAD={self.pad}; cat notes', f'X={self.pad}; cat "$X/a"',
                f'S="{self.pad}/two words"; cat "$S"', f'echo notes && S={self.pad}; cat "$S/data"',
                f'"S={self.pad}"; rm -rf "$S/projects"', f'S\\={self.pad}; rm -rf "$S/projects"',
                f"'S'={self.pad}; rm -rf \"$S/projects\"", f'S""={self.pad}; rm -rf "$S/projects"',
                f'S={self.pad} | rm -rf "$S/x"', f'PWD={self.pad} | rm -rf "$PWD"', f'S=docs; cat "$S/a"')

    def test_options_long_joined_and_after_operands(self):
        self.no(*(self.script(tail) for tail in (
            'sort -obare-link notes', 'sort -Tescape notes', 'cp -atescape notes', 'mv -t.. notes',
            'cp -t "$S" notes', 'printf -v S %s notes; cat "$S/data"', 'printf "%n" S; cat "$S/data"',
            'cat ba\\\nre-link', 'cat -- -escape', 'sort -o -escape notes',
            'sort --co=sh -S 1K "$S/big"', 'sort --compress=x "$S/big"', 'sort --files0-from="$S/list"',
            'rm "$S/a" -victim', 'cat "$S/a" -escape')))

    def test_removals_stay_in_the_folder(self):
        self.yes(*(self.script(tail) for tail in ('rm -rf "$S/work"', 'rmdir "$S/work"', 'mv "$S/a" "$S/b"',
                                                  'rm -f "$S/x"', 'cp "$S/a" copy')))
        self.no(*(self.script(tail) for tail in ('rm -rf "$S/work" .', 'rm README.md "$S/x"', 'mv "$S/a" copy',
                                                 'mv README.md "$S/a"', 'rm -- -x "$S/a"', 'rmdir "$S/a" sub',
                                                 'rm "$S/a" > notes')))

    def test_removals_cannot_invalidate_later_paths(self):
        inside = self.pad / "remove-inside" / "inner" / "deep"
        inside.mkdir(parents=True)
        (self.pad / "remove-data").write_text("inside fixture\n")
        (self.pad.parent / "remove-data").write_text("outside fixture\n")
        (self.pad.parents[1] / "remove-data").write_text("outside fixture\n")
        (self.pad / "remove-gate").symlink_to(inside, target_is_directory=True)
        (self.pad / "remove-read").symlink_to("remove-gate/../../../remove-data")
        folder = self.pad / "remove-tree"
        folder.mkdir()
        (folder / "gate").symlink_to(inside, target_is_directory=True)
        (self.pad / "remove-tree-read").symlink_to("remove-tree/gate/../../../remove-data")
        # These reads resolve inside the pad now. Replacing the intermediate link with
        # a directory would change how its relative .. components resolve; no shell runs.
        self.yes(self.script('cat "$S/remove-read" "$S/remove-tree-read"'),
                 self.script('rm "$S/remove-gate"'), self.script('rm -r "$S/remove-tree"'))
        self.no(*(self.script(tail) for tail in (
            'rm "$S/remove-gate"; mkdir "$S/remove-gate"; cat "$S/remove-read"',
            'rm "$S/remove-gate" && mkdir "$S/remove-gate" && cat "$S/remove-read"',
            'rm "$S/remove-gate"\nmkdir "$S/remove-gate"\ncat "$S/remove-read"',
            'rm -r "$S/remove-tree"; mkdir -p "$S/remove-tree/gate"; cat "$S/remove-tree-read"',
            'rm "$S/remove-gate" | mkdir "$S/remove-gate" | cat "$S/remove-read"',
            'cat "$S/remove-read" | rm "$S/remove-gate"',
            'rmdir "$S/new"; mkdir "$S/new"; cat "$S/remove-read"')))

    def test_copy_destinations_need_their_own_containment(self):
        target = self.pad / "copy-name-target"
        target.write_text("inside fixture\n")
        external = self.outside / "copy-name"
        external.symlink_to(target)
        external_dir = self.outside / "copy-dir"
        external_dir.symlink_to(self.pad, target_is_directory=True)
        self.no(*(self.script(f'cp {flag} "$S/a" "{external}"') for flag in ("-f", "-fn", "-i")),
                self.script(f'cp -f "$S/a" "{external_dir}"'),
                self.script(f'cp -f "$S/a" "{external_dir}/"'),
                self.script(f'cp -f "$S/a" "{external_dir}/."'))
        # Reading an outside link back into the pad does not replace the outside name.
        self.yes(self.script(f'cat "{external}"'), self.script(f'cp "{external}" "$S/copy"'),
                 self.script('cp -f "$S/a" "$S/copy-name-target"'),
                 self.script('mkdir "$S/copy-new"; cp -f "$S/a" "$S/copy-new"'))
        # Implicit children retain the target check, including a destination made earlier.
        folder = self.pad / "copy-implicit"
        folder.mkdir()
        (folder / "a").symlink_to(self.outside / "data")
        self.no(self.script('cp -f "$S/a" "$S/copy-implicit"'))

    def test_sort_and_uniq_output_forms_are_writes(self):
        self.no(self.script('sort -o docs/output docs/input'),
                self.script('sort -uo docs/output docs/input'),
                self.script('uniq docs/input docs/output'),
                self.script('uniq -c docs/input docs/output'))
        self.yes(self.script('sort docs/input'), self.script('uniq docs/input'),
                 self.script('sort -o "$S/output" docs/input'),
                 self.script('sort -o docs/output "$S/input"'),
                 self.script('uniq "$S/input" docs/output'),
                 self.script('uniq docs/input "$S/output"'),
                 self.script('cat "$S/input" | sort -o docs/output'),
                 self.script('cat "$S/input" | uniq docs/input docs/output'))

    def test_recursion_and_links_need_the_folder(self):
        self.yes(self.script('ls -R "$S"'))
        self.no(*(self.script(tail) for tail in ('cp -RL . "$S/copy"', 'cp -R docs "$S/copy"', 'ls -RL . > "$S/l"',
                                                 'diff -r . "$S/x"', 'cp -R "$S/payload" .', 'cp -a "$S/p" docs')))

    def test_operandless_listings_validate_current_directory(self):
        for flags in ("-R", "-aR", "-lR"):
            self.no(self.script(f'ls {flags}'), self.script(f'ls {flags} > "$S/listing"'),
                    f'S={self.pad}; cd "{self.repo}/docs" && ls {flags} > "$S/listing"')
            self.yes(f'S={self.pad}; cd "$S" && ls {flags}',
                     f'S={self.pad}; cd "$S" && ls {flags} > "$S/listing"')
        self.yes(self.script('ls'), f'S={self.pad}; cd "$S" && ls')
        # An implicit operand meets protected-component checks just like an explicit dot.
        for root in (self.repo, self.pad):
            closed = root / ".claude"
            closed.mkdir(exist_ok=True)
            for tail in ('ls', 'ls -R'):
                with self.subTest(root=root, tail=tail):
                    self.assertFalse(hook.proof(self.script(tail), str(closed), str(self.repo), {str(self.pad)}))

    def test_directory_transfers_never_change_later_path_proofs(self):
        folder = self.pad / "transfer-dir"
        folder.mkdir()
        (folder / "k").symlink_to(self.outside, target_is_directory=True)
        # The destination does not exist at hook time. A later read or copy would follow
        # the nested link under its new name; no approved command may relocate that tree.
        self.no(*(self.script(tail) for tail in (
            'mv "$S/transfer-dir" "$S/new"; cat "$S/new/k/data"',
            'cp -R "$S/transfer-dir" "$S/flat"; cat "$S/flat/k/data"',
            'cp -R "$S/transfer-dir" "$S/flat"; cp "$S/a" "$S/flat/k/new"',
            'mv "$S/transfer-dir" "$S/new" | cat "$S/new/k/data"',
            'mv "$S/transfer-dir" "$S/new"',
            'cp -R "$S/a" "$S/b"', 'cp -r "$S/transfer-dir" "$S/flat"',
            'cp -fr "$S/transfer-dir" "$S/flat"')))
        # File copies and moves, including implicit children of a directory, still work.
        src = self.pad / "transfer-file"
        src.write_text("fixture\n")
        self.yes(self.script('cp "$S/transfer-file" "$S/b"; cat "$S/b"'),
                 self.script('cp "$S/transfer-file" "$S/transfer-dir"'),
                 self.script('mv "$S/transfer-file" "$S/transfer-dir"'))

    def test_move_links_and_implicit_targets(self):
        folder = self.pad / "move-links"
        folder.mkdir()
        (self.pad / "move-file").write_text("fixture\n")
        # This relative link resolves within the pad now, but changes target when moved.
        (folder / "link").symlink_to("../move-file")
        self.no(self.script('mv "$S/move-links/link" "$S/relocated"; cat "$S/relocated"'),
                self.script('mv "$S/move-links/link/" "$S/relocated"'),
                self.script('mv "$S/move-links/link/." "$S/relocated"'))
        dest = self.pad / "move-dest"
        dest.mkdir()
        (dest / "move-file").symlink_to(self.outside / "data")
        self.no(self.script('mv "$S/move-file" "$S/move-dest"'))
        self.yes(self.script('cp "$S/move-links/link" "$S/copied"; cat "$S/copied"'))

    def test_diff_never_reads_implicit_directory_children(self):
        folder = self.pad / "diff-dir"
        folder.mkdir()
        (folder / "data").symlink_to(self.outside / "data")
        (self.pad / "data").write_text("inside fixture\n")
        (self.pad / "bare-link").write_text("inside fixture\n")
        # diff DIR FILE (in either order) reads DIR/basename(FILE), even without -r.
        self.no(self.script('diff . "$S/bare-link"'), self.script('diff "$S/bare-link" .'),
                *(self.script(tail) for tail in (
                    'diff "$S/diff-dir" "$S/data"', 'diff "$S/data" "$S/diff-dir"',
                    'diff "$S/diff-dir" "$S/diff-dir"', 'diff -q "$S/diff-dir" "$S/data"')))
        self.yes(self.script('diff "$S/a" docs/a'), self.script('diff -u "$S/a" "$S/b"'))

    def test_hard_links_never_carry_a_write_or_read_outside(self):
        # A uv venv on ext4 hard-links its files into the shared cache (review of 2026-12-15).
        venv = self.repo / ".venv" / "mod"
        venv.mkdir(parents=True)
        cache = self.outside / "cache-mod.py"
        cache.write_text("ORIGINAL\n")
        os.link(cache, venv / "__init__.py")
        os.link(cache, self.pad / "hl")
        (self.pad / "a").write_text("a\n")
        target = ".venv/mod/__init__.py"
        self.no(self.script(f'cp "$S/a" {target}'), self.script(f'cat "$S/a" > {target}'),
                self.script(f'cat "$S/a" | tee {target}'), self.script('cat "$S/hl"'),
                self.script('echo x >> "$S/hl"'))
        self.yes(self.script('cp "$S/a" .venv/mod/plain.py'), self.script('cat "$S/a"'))

    def test_repo_holding_home_is_no_worktree(self):
        home = T / "home-repo"
        (home / "notes").mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(home)], check=True)
        digits = "%012d" % (int(hashlib.sha256(self.sid.encode()).hexdigest()[:16], 16) % 10 ** 12)
        pad = self.tmp / ("claude-%d" % os.getuid()) / "s" / digits / hook.PAD
        pad.mkdir(parents=True, exist_ok=True)
        command = f'S={pad}; cp "$S/a" {home}/.ssh/authorized_keys'
        self.assertTrue(self.decide(command, cwd=str(home / "notes")))   # a plain repo: its own tree
        for spelling in (home, home / "notes"):
            with self.subTest(home=str(spelling)), patch.dict(os.environ, HOME=str(spelling)):
                self.assertFalse(self.decide(command, cwd=str(home / "notes")))
                self.assertFalse(self.decide(f'S={pad}; cp "$S/a" notes-copy', cwd=str(home / "notes")))

    def test_closed_folders(self):
        (self.repo / ".claude" / "wt" / "other").mkdir(parents=True, exist_ok=True)
        if not (self.repo / "settings-link").exists():
            (self.repo / "settings-link").symlink_to(self.repo / ".claude")
        closed = ['cp "$S/a" .claude/settings.local.json', 'cp "$S/a" .git/hooks/pre-commit',
                  f'cat "{self.repo}/.git/config"', 'cp "$S/a" .claude/wt/other/f',
                  'cp "$S/a" settings-link/settings.json', 'echo x > .claude/x', 'cd ./.claude && cat "$S/x"',
                  'cp "$S/.git" .', 'cp "$S/.claude" .', 'cp "$S/a" "$S/.mcp.json" .', 'cp "$S/x" .mcp.json',
                  'cp "$S/x" .envrc', 'cp "$S/x" .vscode/tasks.json']
        # APFS and other case-insensitive volumes: one folder under any case
        closed += ['cp "$S/a" .Claude/settings.local.json', 'cp "$S/a" .GIT/config',
                   f'cp "$S/a" "{str(self.repo).upper()}/.claude/x"']
        self.no(*(self.script(tail) for tail in closed))
        self.yes(self.script('cp "$S/a" docs/claude-notes'), self.script('cp "$S/a" docs'))

    def test_round_two_shapes(self):
        # zsh evaluates printf %d's argument and test -t's operand as arithmetic: an assignment
        self.no(*(self.script(t) for t in (
            'printf %d S=0 > "$S/o"; rm -rf "$S/x"', 'test -t S=0; mv "$S/a" "$S/b"', 'test -t 1',
            'printf %s%d x S=0 > "$S/o"', 'printf "%d" 5 > "$S/o"', 'test S=0 -eq 1', 'test -f "$S/a" -o x')))
        # BSD letters: cp -S, ls -I, ls -w take no value there
        self.no(*(self.script(t) for t in ('cp -S "$S/.git" .', 'cp -RLS . "$S/copy"', 'ls -RLI . > "$S/l"',
                                           'ls -RLw . > "$S/l"', 'rmdir -p "$S/a/b"', 'diff -r "$S/a" "$S/b"')))
        # a destination an earlier segment makes, and closed names inside the scratch folder too
        self.no(*(self.script(t) for t in ('mkdir docs/sub && cp "$S/.git" docs/sub', 'mkdir newd; cp "$S/.claude" newd',
                                           'cat "$S/x" > "$S/clone/.git/config"', 'cp "$S/x" "$S/clone/.git/hooks/pre-commit"',
                                           'cp "$S/x" .gemini/settings.json', 'cp "$S/x" .codex/config.toml',
                                           'cp "$S/x" .pre-commit-config.yaml')))
        # rm and mv judge the name itself, not only where a link leads
        if not (self.repo / "padlink").exists():
            (self.repo / "padlink").symlink_to(self.pad, target_is_directory=True)
        self.no(self.script('rm padlink'), self.script('rm -r padlink'), self.script('mv padlink "$S/x"'))
        # a write of its own, beside a mention of the scratch folder, needs the folder itself
        self.no(f'S={self.pad}; ls "$S"; cp README.md docs/copy', f'S={self.pad}; test -d "$S"; tee check.sh < README.md')
        self.yes(self.script('cat "$S/a" | sort > docs/sorted'), self.script('test -d "$S/a" && cp "$S/a" docs/a'))

    def test_hook_scope_and_missing_identity(self):
        for change in ({"tool_name": "Read"}, {"hook_event_name": "PermissionRequest"},
                       {"session_id": ""}, {"session_id": "../session-a"}, {"regatta_cli": "codex"},
                       {"cwd": str(self.outside)}, {"permission_mode": "plan"},
                       {"permission_mode": "bypassPermissions"}):
            with self.subTest(change=change):
                self.assertFalse(self.decide(f'cat "{self.pad}/data"', **change))
        for mode in ("acceptEdits", "auto"):
            self.assertTrue(self.decide(f'cat "{self.pad}/data"', permission_mode=mode))
        for key in ("run_in_background", "dangerouslyDisableSandbox"):
            data = self.payload(f'cat "{self.pad}/data"')
            data["tool_input"][key] = True
            self.assertFalse(hook.approvable(data))
        self.no("cat README.md", f'S={self.pad}; cat README.md', f'S={self.pad}')

    def test_temp_alias(self):
        alias = T / "tmp-alias"
        if not alias.exists():
            alias.symlink_to(self.tmp, target_is_directory=True)
        with patch.dict(os.environ, CLAUDE_CODE_TMPDIR=str(alias)):
            self.assertTrue(self.decide(f'cat "{self.pad}/data"'))

    def test_entered_worktree_with_original_project_dir(self):
        subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=Test",
                        "-c", "user.email=t@t", "commit", "--allow-empty", "-qm", "base"], check=True)
        wt = T / "worktree"
        subprocess.run(["git", "-C", str(self.repo), "worktree", "add", "-qb", "work", str(wt)], check=True)
        with patch.dict(os.environ, CLAUDE_PROJECT_DIR=str(self.repo)):
            self.assertTrue(self.decide(f'cp "{self.pad}/report" local-copy', cwd=str(wt)))
            self.assertFalse(self.decide(f'cp "{self.pad}/report" "{self.repo}/copy"', cwd=str(wt)))

    def test_git_root_removes_only_its_output_newline(self):
        for index, suffix in enumerate((" ", "  ", "\t", "\n", "\r")):
            tree = str(T / ("whitespace-root-%d" % index + suffix))
            result = subprocess.CompletedProcess([], 0, stdout=os.fsencode(tree) + b"\n", stderr=b"")
            with self.subTest(suffix=repr(suffix)), patch.object(hook.subprocess, "run", return_value=result):
                context = hook.roots(self.payload("cat README.md", cwd=tree))
                self.assertIsNotNone(context)
                self.assertEqual(context[:2], (tree, tree))

    def test_space_ending_worktree_never_grants_its_trimmed_sibling(self):
        # Real git output through the hook's own capture: text mode once turned "\r\n" into "\n".
        digits = "%012d" % (int(hashlib.sha256(self.sid.encode()).hexdigest()[:16], 16) % 10 ** 12)
        pad = self.tmp / ("claude-%d" % os.getuid()) / "s" / digits / hook.PAD
        pad.mkdir(parents=True, exist_ok=True)
        prefix = f'cat "{pad}/input"; '
        for name, suffix in (("space", " "), ("return", "\r")):
            tree, sibling = T / (name + "-root" + suffix), T / (name + "-root")
            tree.mkdir()
            sibling.mkdir()
            subprocess.run(["git", "init", "-q", str(tree)], check=True)
            with self.subTest(suffix=repr(suffix)):
                context = hook.roots(self.payload("cat README.md", cwd=str(tree)))
                self.assertIsNotNone(context)
                self.assertEqual(context[1], os.path.realpath(tree))
            with self.subTest(suffix=repr(suffix), path="own relative operand"):
                self.assertTrue(self.decide(prefix + 'cat README.md', cwd=str(tree)))
            with self.subTest(suffix=repr(suffix), path="trimmed sibling"):
                self.assertFalse(self.decide(prefix + f'cat "{sibling}/data"', cwd=str(tree)))

    def test_inherited_git_environment_never_selects_the_worktree(self):
        foreign = T / "foreign-repo"
        foreign.mkdir()
        subprocess.run(["git", "init", "-q", str(foreign)], check=True)
        overrides = (
            {"GIT_DIR": str(foreign / ".git"), "GIT_WORK_TREE": str(foreign),
             "GIT_COMMON_DIR": str(foreign / ".git")},
            {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.worktree",
             "GIT_CONFIG_VALUE_0": str(foreign)},
        )
        for env in overrides:
            with self.subTest(env=env), patch.dict(os.environ, env):
                self.assertFalse(self.decide(self.script(f'cat "{foreign}/data"')))
                self.assertTrue(self.decide(f'cp "{self.pad}/report" "{self.repo}/copy"'))

    def test_redirected_folder_never_grants_its_target(self):
        sid = "redirected-session"
        link = self.pad.parent.parent / sid / hook.PAD
        link.parent.mkdir()
        link.symlink_to(self.outside, target_is_directory=True)
        self.assertFalse(self.decide(f'cat "{link}/data"', session_id=sid))

    def test_real_hook_json_and_silent_errors(self):
        def run(raw):
            return subprocess.run([sys.executable, str(L / "hooks/scratch_allow.py")], input=raw,
                                  text=True, capture_output=True, timeout=5)
        good = run(json.dumps(self.payload(f'cat "{self.pad}/data"')))
        self.assertEqual(good.returncode, 0)
        self.assertEqual(good.stderr, "")
        self.assertEqual(json.loads(good.stdout)["hookSpecificOutput"]["permissionDecision"], "allow")
        for raw in ("{", "[]", "null", json.dumps(self.payload(f'cat "{self.outside}/data"')),
                    json.dumps(self.payload(f'cat "{self.pad}/unclosed'))):
            with self.subTest(raw=raw):
                bad = run(raw)
                self.assertEqual((bad.returncode, bad.stdout, bad.stderr), (0, "", ""))

    def test_git_timeout_never_grants(self):
        with patch.object(hook.subprocess, "run", side_effect=subprocess.TimeoutExpired("git", 2)):
            with patch.object(sys, "stdin", io.StringIO(json.dumps(self.payload(f'cat "{self.pad}/data"')))):
                with self.assertRaises(subprocess.TimeoutExpired):
                    hook.main()   # the entrypoint catches this; it has printed no decision

    def test_parallel_guard_keeps_its_denial(self):
        guarded = self.repo / "closed"
        guarded.mkdir()
        data = self.payload(self.script(f'cat "{guarded}/data"'))
        self.assertTrue(hook.approvable(data))
        with patch.object(hook.fence, "secrets_dirs", return_value=[str(guarded)]):
            with patch.object(sys, "stdin", io.StringIO(json.dumps(data))), contextlib.redirect_stdout(io.StringIO()) as out:
                hook.fence.main()
        self.assertEqual(json.loads(out.getvalue())["hookSpecificOutput"]["permissionDecision"], "deny")
        wiring = json.loads((L / "hooks/hooks.json").read_text())["hooks"]["PreToolUse"]
        entries = [e for e in wiring if any("scratch_allow.py" in h["command"] for h in e["hooks"])]
        self.assertEqual([e["matcher"] for e in entries], ["Bash"])
        self.assertTrue(any("secrets_guard.py" in h["command"] for e in wiring for h in e["hooks"]))

    @contextlib.contextmanager
    def results(self, login_name=".claude"):
        # All policy and login files belong to this case, including the space-bearing login.
        with tempfile.TemporaryDirectory(dir=T) as tmp:
            area = Path(tmp)
            login = area / login_name
            slug = re.sub(r"[^A-Za-z0-9]", "-", str(self.repo))
            root = login / "projects" / slug / self.sid / "tool-results"
            root.mkdir(parents=True)
            file = root / "output.txt"
            file.write_text("start\nmatch\nend\n")
            registry = area / "repos.json"
            registry.write_text(json.dumps({"repos": {}, "scopes": {}}))
            with patch.dict(os.environ, CLAUDE_CONFIG_DIR=str(login), CLAUDE_REPOS_JSON=str(registry)):
                yield file, registry

    def test_measured_result_shapes_and_login_layouts(self):
        for login in (".claude", ".claude-work", "Library/Application Support/profiles/work"):
            with self.subTest(login=login), self.results(login) as (file, _):
                self.yes(f'sed -n \'/^match/,$p\' "{file}" | cut -c1-300 | head -40',
                         f'sed -n \'120,$p\' "{file}" | cut -c1-300 | tail -40',
                         f'LC_ALL=C sed -n \'120,$p\' "{file}" | cut -c1-300 | tail -40',
                         f'cd "{self.repo}"; sed -n \'/match/,$p\' "{file}"',
                         f'cd "{self.repo}" && sed -n \'/match/,$p\' "{file}"',
                         f'cat "{file}" | grep -n "match" | cut -c 1-200 | tail -n 30',
                         f'head -c 20 "{file}" | wc -c', f'cat -n "{file}"')
                for name in ("F", "D", "f", "T", "S", "P", "R"):
                    self.yes(f'{name}="{file}"; grep -n "match" "${name}" | cut -c1-200 | tail -30; '
                             f'echo; sed -n \'/start/,/end/p\' "${name}" | cut -c1-1800',
                             f'{name}="{file.parent}"; sed -n \'1,$p\' "${{{name}}}/output.txt"')
                    unquoted = f'{name}="{file}"; grep -n "match" ${name} | cut -c1-200 | tail -30'
                    (self.no if " " in str(file) else self.yes)(unquoted)

    def test_result_sed_has_only_one_address_print_program(self):
        with self.results() as (file, _):
            for program in ("1p", "$p", "1,20p", "1,$p", "/match/p", "/^match$/,$p",
                            r"/a\/b/,$p", r"/a\.b/,/end/p", "/[a-z]/p"):
                self.yes(f"sed -n '{program}' {file}")
            self.yes(f'sed -n "1,20p" {file}', f'sed -n "/match/p" {file}')
            for program in ("1w out", "1e echo x", "1r other", "s/a/b/p", "1p;w out", "1p\n1p",
                            "1{p}", "1p p", "/x/w out", "1,$p;1e echo x", r"/a\x/p", "/x/Ip",
                            "/x/,$p\n", "0~2p", "1,+2p", "1!p", "/unterminatedp"):
                self.no(f"sed -n '{program}' {file}")
            self.no(f'sed -n "1,$p" {file}', f'sed -n "/!x/p" {file}',
                    f"sed -n '1p' '2p' {file}", f"sed -n -e '1p' {file}",
                    f"sed -n -f {file} {file}", f"sed -ni '1p' {file}",
                    f"sed -n '1p' -i {file}", f"sed '1p' {file}",
                    f"sed -n '1p'\"\" {file}")

    def test_result_files_do_not_extend_scratch_writes(self):
        with self.results() as (file, _):
            self.no(f"sed -n '1p' {file} > {self.pad}/copy",
                    f"sed -n '1p' {file} >> {file}", f"cat < {file}",
                    f"cat {file} | tee {self.pad}/copy", f"cp {file} {self.pad}/copy",
                    f"cat {file}; touch {self.pad}/new", f"cat {file}; cat README.md",
                    f"cat {file} | sort", f"cat {file} | grep -f {file}",
                    f"cat {file} | head --lines=10", f"cat {file} | cut -c1-20 --output=copy",
                    f"cat {file} | sed -n '1p;w copy'", f"sed -n '1p' {self.pad}/a",
                    f"cat {file}; echo text", f"cat {file} &", f"cat {file} || cat {file}",
                    f"F={file} cat {file}", f"X={file}; cat $X", f"F={file} | cat $F",
                    f'F="{file}"; cat "$F:h/output.txt"', f'F="{file}"; cat "$(cat $F)"')
            # A bare redirect is never grep's pattern: the shell truncates the file it names.
            self.no(f"grep > {file}", f"grep >> {file}", f"grep -n > {file}", f"grep < {file}", f"grep [ {file}",
                    f"cat {file} | grep > {file}", f"cat {file} | grep -n >> {file}", f"grep > {file} {file}",
                    f'F="{file}"; grep > "$F"', f"grep > {file} match {file}")
            self.yes(f'grep ">" {file}', f'grep -n "<" {file}')
            # The old lexer still refuses single quotes and backslashes outside sed's program.
            self.no(f"cat '{file}'", f"grep -n 'match' {file}", f'grep -n "a\\.b" {file}')

    def test_result_identity_is_session_project_and_active_login(self):
        with self.results() as (file, _):
            root = file.parent
            project = root.parents[1]
            login = root.parents[3]
            wrong = (project / "session-b" / "tool-results" / "other.txt",
                     project.parent / "another-project" / self.sid / "tool-results" / "other.txt",
                     login.parent / ".claude-other" / "projects" / project.name / self.sid / "tool-results" / "other.txt",
                     root.parent / "subagents" / "other.jsonl", project / (self.sid + ".jsonl"),
                     root / "other.jsonl", root / "other.JSONL", root / "subagents" / "other.txt")
            for path in wrong:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("outside allowance\n")
                self.no(f"sed -n '1p' {path}", f"cat {file} {path}")
            self.assertFalse(self.decide(f"cat {file}", session_id="session-b"))
            transcript = str(project / (self.sid + ".jsonl"))
            self.assertTrue(self.decide(f"cat {file}", transcript_path=transcript))
            self.assertFalse(self.decide(f"cat {file}", transcript_path=str(wrong[1])))
            self.assertFalse(self.decide(f"cat {file}", transcript_path=str(project / "session-b.jsonl")))
            self.no(f"cat {root}/../tool-results/output.txt", f"cat {root}//output.txt")
            with patch.dict(os.environ, CLAUDE_CONFIG_DIR=str(login.parent / ".claude-other")):
                self.no(f"cat {file}")

    def test_result_links_and_special_files_never_qualify(self):
        with self.results() as (file, _):
            root = file.parent
            (root / "link.txt").symlink_to(file)
            (root / "escape.txt").symlink_to(self.outside / "data")
            os.link(self.outside / "data", root / "hard.txt")
            (root / "folder.txt").mkdir()
            os.mkfifo(root / "pipe.txt")
            (root / "star*.txt").write_text("literal glob filename\n")
            for name in ("link.txt", "escape.txt", "hard.txt", "folder.txt", "pipe.txt", "missing.txt", "star*.txt"):
                self.no(f"sed -n '1p' {root / name}")
            self.no(f'F="{root}/star*.txt"; cat $F', f'cat "{root}/star*.txt"')
            saved = root.with_name("saved")
            root.rename(saved)
            root.symlink_to(saved, target_is_directory=True)
            self.no(f"cat {file}")

    def test_result_registry_must_read_and_every_scope_counts(self):
        with self.results() as (file, registry):
            for contents in ("{", "[]", "null", '{"scopes":{"sealed":{"confidential":true,"repos":"*"}}}'):
                registry.write_text(contents)
                self.no(f"cat {file}")
            registry.unlink()
            self.no(f"cat {file}")
            registry.symlink_to(registry.with_name("absent.json"))
            self.no(f"cat {file}")
            registry.unlink()
            scopes = {"open": {"repos": ["*"]},
                      "sealed": {"confidential": True, "repos": [str(self.repo)]}}
            registry.write_text(json.dumps({"scopes": scopes}))
            self.no(f"cat {file}", f"sed -n '/match/,$p' {file}")
            scopes = dict(reversed(list(scopes.items())))
            registry.write_text(json.dumps({"scopes": scopes}))
            self.no(f"cat {file}")
            registry.write_text(json.dumps({"scopes": {"sealed": {"confidential": True,
                                                                   "repos": [str(self.outside)]}}}))
            self.yes(f"cat {file}")
            with patch.dict(os.environ, CLAUDE_PROJECT_DIR=str(self.outside)):
                self.no(f"cat {file}")
            from design_route import core
            with patch.object(core(), "read_registry", side_effect=PermissionError("fixture")):
                self.no(f"cat {file}")
            registry.write_text(json.dumps({"repos": {}, "scopes": {}}))
            with patch.object(core(), "worktree_records", return_value=[]):
                self.no(f"cat {file}")

    def test_result_repo_nested_in_a_confidential_one(self):
        with self.results() as (file, registry):
            sealed = registry.parent / "sealed"
            nested, plain = sealed / "vendor" / "lib", sealed / "src"
            plain.mkdir(parents=True)
            for repo in (sealed, nested):
                subprocess.run(["git", "init", "-q", str(repo)], check=True)
            link = registry.parent / "by-link"
            link.symlink_to(nested, target_is_directory=True)

            def reads(cwd):
                own = file.parents[3] / re.sub(r"[^A-Za-z0-9]", "-", str(cwd)) / self.sid / "tool-results" / "o.txt"
                own.parent.mkdir(parents=True, exist_ok=True)
                own.write_text("own output\n")
                return self.decide(f"cat {own}", cwd=str(cwd))
            self.assertEqual([reads(p) for p in (nested, link, plain)], [True, True, True])
            registry.write_text(json.dumps({"scopes": {"open": {"repos": ["*"]}, "sealed": {
                "confidential": True, "repos": [str(sealed)]}}}))
            self.assertEqual([reads(p) for p in (nested, link, plain, sealed)], [False] * 4)
            self.yes(f"cat {file}")
            # Started in the confidential repo's folder, moved to an open one since.
            with patch.dict(os.environ, CLAUDE_PROJECT_DIR=str(plain)):
                self.no(f"cat {file}")

    def test_result_paths_elsewhere_read_no_registry(self):
        with self.results() as (file, _), patch.object(hook, "result_roots", return_value=set()) as asked:
            self.no("cat README.md", f"cat {self.outside}/data", f"cat {file} {self.outside}/data")
            self.assertFalse(asked.called)
            self.no(f"cat {file}")
            self.assertTrue(asked.called)

    def test_result_default_login_and_same_repo_worktree(self):
        # The default root is derived from HOME, never from the command or transcript path.
        with self.results() as (file, registry):
            login = file.parents[4]
            with patch.dict(os.environ, HOME=str(login.parent)):
                old = os.environ.pop("CLAUDE_CONFIG_DIR")
                try:
                    self.yes(f"cat {file}")
                finally:
                    os.environ["CLAUDE_CONFIG_DIR"] = old
            wt = registry.parent / "checkout"
            subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=Test",
                            "-c", "user.email=t@t", "commit", "--allow-empty", "-qm", "results base"], check=True)
            subprocess.run(["git", "-C", str(self.repo), "worktree", "add", "-qb", "result-work", str(wt)], check=True)
            try:
                self.assertTrue(self.decide(f"sed -n '1,$p' {file}", cwd=str(wt)))
                slug = re.sub(r"[^A-Za-z0-9]", "-", str(wt))
                other = login / "projects" / slug / self.sid / "tool-results" / "output.txt"
                other.parent.mkdir(parents=True)
                other.write_text("same repository, different start\n")
                self.yes(f"cat {other}")
                self.no(f"cat {file} {other}")
                registry.write_text(json.dumps({"scopes": {"sealed": {"confidential": True,
                                                                       "repos": [str(self.repo)]}}}))
                self.assertFalse(self.decide(f"cat {file}", cwd=str(wt)))
            finally:
                subprocess.run(["git", "-C", str(self.repo), "worktree", "remove", str(wt)], check=True)

    def test_result_real_hook_json_and_silent_refusal(self):
        with self.results("Library/Application Support/profiles/work") as (file, registry):
            def run(command):
                return subprocess.run([sys.executable, str(L / "hooks/scratch_allow.py")],
                                      input=json.dumps(self.payload(command)), text=True,
                                      capture_output=True, timeout=5)
            good = run(f'sed -n \'/match/,$p\' "{file}" | cut -c1-300 | head -40')
            self.assertEqual((good.returncode, good.stderr), (0, ""))
            self.assertEqual(json.loads(good.stdout)["hookSpecificOutput"]["permissionDecision"], "allow")
            registry.write_text("{")
            bad = run(f'cat "{file}"')
            self.assertEqual((bad.returncode, bad.stdout, bad.stderr), (0, "", ""))


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]])
