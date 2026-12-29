"""Public sources may not silently depend on files the twin never gets."""
from pathlib import Path
import tempfile
import unittest

import public_files as public


class PublicFiles(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.caller = "modules/sample/bin/caller"
        self.files = {self.caller, "modules/sample/lib/helper.py", "modules/sample/lib/more.py",
                      "modules/sample/lib/setup.sh", "modules/sample/settings/reasons.json"}

    def audit(self, text, extra=()):
        p = self.root / self.caller
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        return public.audit(self.root, self.files, {self.caller, *extra})

    def test_missing_import_aliases_and_from(self):
        for text in ("import helper", "import helper as h", "from helper import read", "import os, helper, more"):
            with self.subTest(text=text):
                bad, optional = self.audit(text)
                self.assertTrue(any("lib/helper.py" in b for b in bad), bad)
                self.assertFalse(optional)

    def test_source_open_and_joined_data(self):
        for text in ('source "$B/../lib/setup.sh"', '. $B/../lib/setup.sh', 'source ../lib/setup.sh',
                     '. modules/sample/lib/setup.sh',
                     'open("modules/sample/settings/reasons.json")',
                     '(HERE / "settings" / "reasons.json").read_text()'):
            with self.subTest(text=text):
                self.assertTrue(self.audit(text)[0], text)

    def test_listing_the_dependency_passes(self):
        p = self.root / "modules/sample/lib/helper.py"
        p.parent.mkdir(parents=True)
        p.write_text("import json\n")
        self.assertEqual(self.audit("import helper", ["modules/sample/lib/helper.py"]), ([], []))

    def test_optional_reference_does_not_excuse_another_reference(self):
        bad, optional = self.audit('import helper  # public-deps: optional — ImportError returns no report\n'
                                   '\nimport helper\n')
        self.assertEqual(len(optional), 1)
        self.assertEqual(len(bad), 1)
        self.assertIn(":3 ->", bad[0])

    def test_path_bound_before_read_and_guarded_import(self):
        bad, _ = self.audit('data = HERE / "settings/reasons.json"\ndata.read_text()\n')
        self.assertEqual(len(bad), 1)
        self.assertIn("settings/reasons.json", bad[0])
        self.assertEqual(self.audit('if (HERE / "lib/helper.py").is_file():\n    import helper\n'), ([], []))
        self.assertTrue(self.audit('if (HERE / "lib/helper.py").is_file() or enabled:\n    import helper\n')[0])
        self.assertTrue(self.audit('if (HERE / "lib/more.py").is_file():\n    import helper\n')[0])

    def test_guard_does_not_excuse_later_import_or_the_absence_branch(self):
        bad, _ = self.audit('if (HERE / "lib/helper.py").is_file():\n    import helper\nimport helper\n')
        self.assertEqual(len(bad), 1)
        self.assertTrue(self.audit('if not (HERE / "lib/helper.py").is_file():\n    import helper\n')[0])

    def test_shell_presence_guards_are_scoped_and_disjunction_does_not_prove_presence(self):
        self.assertEqual(self.audit('if [ -f "$B/../lib/setup.sh" ]; then\n  source "$B/../lib/setup.sh"\nfi\n'), ([], []))
        self.assertTrue(self.audit('if [ -f "$B/../lib/setup.sh" ] || enabled; then\n  source "$B/../lib/setup.sh"\nfi\n')[0])
        self.assertTrue(self.audit('if [ -f "$B/../lib/setup.sh" ]; then\n  :\nfi\nsource "$B/../lib/setup.sh"\n')[0])

    def test_importerror_fallback_and_python_heredoc(self):
        self.assertEqual(self.audit('try:\n    import helper\nexcept ImportError:\n    helper = None\n'), ([], []))
        self.assertTrue(self.audit("python3 - <<'PY'\nimport helper\nPY\n")[0])

    def test_file_fallback_does_not_excuse_an_import(self):
        self.assertEqual(self.audit('try:\n    open("settings/reasons.json")\nexcept OSError:\n    pass\n'), ([], []))
        self.assertTrue(self.audit('try:\n    import helper\nexcept OSError:\n    pass\n')[0])
        self.assertTrue(self.audit('try:\n    open("settings/reasons.json")\nexcept ImportError:\n    pass\n')[0])

    def test_optional_peer_and_skiptest_early_returns(self):
        self.assertEqual(self.audit('def read():\n    p = common.tool("lib/setup.sh")\n    if not p:\n'
                                    '        return None\n    return p.read_text()\n'), ([], []))
        self.assertTrue(self.audit('def read():\n    p = "lib/setup.sh"\n    if not p:\n'
                                   '        return None\n    return p.read_text()\n')[0])
        self.assertEqual(self.audit('def test_read():\n    p = HERE / "lib/setup.sh"\n    if not p.is_file():\n'
                                    '        self.skipTest("private installer")\n    p.read_text()\n'), ([], []))

    def test_skip_decorator_proves_presence_from_its_condition_alone(self):
        for condition in ('True', '"lib/helper.py"',
                          '(HERE / "lib/helper.py").is_file() or enabled'):
            with self.subTest(condition=condition):
                text = ('@unittest.skipUnless(%s, "lib/helper.py integration")\n'
                        'def test_read():\n    import helper\n') % condition
                self.assertTrue(self.audit(text)[0])
        self.assertEqual(self.audit('@unittest.skipUnless((HERE / "lib/helper.py").is_file(), "integration")\n'
                                    'def test_read():\n    import helper\n'), ([], []))
        self.assertTrue(self.audit('@unittest.skipUnless((HERE / "lib/more.py").is_file(), "lib/helper.py")\n'
                                   'def test_read():\n    import helper\n')[0])

    def test_an_extensionless_tool_joined_to_a_folder_is_a_file(self):
        self.files.add("modules/sample/bin/host-tool")
        for text in ('out=$("$B/host-tool" keys)\nfi\n', '! "$B/host-tool" keys | grep -q x\nfi\n',
                     'if A=1 "$B/host-tool" keys; then :; fi\n', 'python3 "$B/host-tool" keys\nfi\n',
                     'load_source("t", str(HERE / "host-tool"))\n', 'p = B / "host-tool"\np.read_text()\n'):
            with self.subTest(text=text):
                self.assertIn("bin/host-tool", "".join(self.audit(text)[0]))
        # a word that is no path, a name a fixture writes for itself, and one no module holds
        for text in ('echo host-tool keys\nfi\n', 'check "$(host-tool keys)" x\nfi\n', '"$T/host-tool" keys\nfi\n',
                     '"$B/other-tool" keys\nfi\n', 'open("host-tool")\n'):
            with self.subTest(text=text):
                self.assertEqual(self.audit(text), ([], []))

    def test_a_script_started_from_python(self):
        self.files.add("modules/sample/bin/host-tool")
        run = 'subprocess.run([sys.executable, str(HERE / "lib/helper.py")])\n'
        for text in (run, 'subprocess.Popen([str(HERE / "host-tool"), "keys"])\n', 'subprocess.check_output(args=[HERE / "host-tool"])\n',
                     'os.execv(HERE / "host-tool", ["host-tool"])\n', 'tool = HERE / "host-tool"\nrun([tool, "keys"])\n',
                     'try:\n    %sexcept OSError:\n    pass\n' % run,   # python3 starts all the same: nothing is raised
                     'subprocess.run([sys.executable, "-c", "import helper"])\n'):
            with self.subTest(text=text):
                self.assertTrue(self.audit(text)[0])
        for text in ('subprocess.run([str(T / "host-tool")])\n', 'subprocess.run(["host-tool", "keys"])\n',
                     'subprocess.run(["x"], env=dict(E, TOOL=str(HERE / "host-tool")), cwd=HERE / "host-tool")\n',
                     'try:\n    subprocess.run([str(HERE / "host-tool")])\nexcept OSError:\n    pass\n',
                     'if (HERE / "lib/helper.py").is_file():\n    ' + run,
                     'if (HERE / "lib/helper.py").is_file():\n    subprocess.run([sys.executable, "-c", "import helper"])\n'):
            with self.subTest(text=text):
                self.assertEqual(self.audit(text), ([], []))

    def test_an_f_string_under_a_folder(self):
        self.files.add("modules/sample/bin/host-tool")
        for text in ('open(f"{HERE}/settings/reasons.json")\n', 'subprocess.run([f"{HERE}/host-tool"])\n'):
            with self.subTest(text=text):
                self.assertTrue(self.audit(text)[0])
        for text in ('open(f"{T}/settings/reasons.json")\n', 'open(f"{HERE}/{name}/reasons.json")\n', 'open(f"{name}helper.py")\n'):
            with self.subTest(text=text):
                self.assertEqual(self.audit(text), ([], []))

    def test_every_interpreter_and_the_scripts_own_folder(self):
        for text in ('sh "$B/../lib/setup.sh"', 'zsh ../lib/setup.sh', 'node "$B/../lib/setup.sh"', 'x="$(python3 "$B/../lib/helper.py")"',
                     '(python3 ../lib/helper.py)', 'python3 "$(dirname "$0")/../lib/helper.py"', 'bash $(dirname $0)/../lib/setup.sh',
                     '. "$(dirname "${BASH_SOURCE[0]}")/../lib/setup.sh"', 'bash "${0%/*}/../lib/setup.sh"'):
            with self.subTest(text=text):
                self.assertTrue(self.audit(text + '\nfi\n')[0])
        self.files.add("modules/sample/bin/host-tool")
        self.assertTrue(self.audit('"$(dirname "$0")/host-tool" keys\nfi\n')[0])
        for text in ('sh "$T/setup.sh"', 'echo "$(dirname "$0")/../lib/setup.sh"', 'bash "$(dirname "$log")/setup"'):
            with self.subTest(text=text):
                self.assertEqual(self.audit(text + '\nfi\n'), ([], []))

    def test_the_code_of_python_c(self):
        for text in ("python3 -c 'import helper'", "python3 -I -B -c 'import sys; import helper; helper.x()'", 'python3 -c "import helper"',
                     'x="$(python3 -c "import sys, helper; print(\\"a b\\")")"', 'python3 -c \'\nimport json\nimport helper\n\'',
                     "python3 -c 'import sys; p = \"'\"$B\"'\"; import helper'", 'python3 -c "import json; $x = (; import helper"'):
            with self.subTest(text=text):
                self.assertTrue(self.audit(text + '\nfi\n')[0])
        for text in ("python3 -c 'import json'; echo 'import helper'", "grep -c 'import helper' x",
                     'if [ -f "$B/../lib/helper.py" ]; then\n  python3 -c \'import helper\'\nfi\n(',
                     'if [ -f "$B/../lib/helper.py" ]; then\n  python3 - <<\'PY\'\nimport helper\nPY\nfi\n('):
            with self.subTest(text=text):
                self.assertEqual(self.audit(text + '\nfi\n'), ([], []))

    def test_each_word_of_a_command_is_judged_alone(self):
        for text in ('subprocess.run([sys.executable, str(HERE / "lib/helper.py"), str(T / "out")])\n',
                     'load_source("x", str(HERE / "lib/helper.py"), T)\n'):
            with self.subTest(text=text):
                self.assertTrue(self.audit(text)[0])
        self.assertEqual(self.audit('subprocess.run([sys.executable, str(T / "lib/helper.py"), "x"])\n'), ([], []))

    def test_a_script_missing_under_python_is_never_a_handled_program(self):
        self.files.add("modules/sample/bin/host-tool")
        tried = 'try:\n    subprocess.run(%s)\nexcept OSError:\n    pass\n'
        words = '[sys.executable, str(HERE / "lib/helper.py")]'
        for text in ('cmd = %s\n' % words + tried % 'cmd', tried % '[sys.executable] + [str(HERE / "lib/helper.py")]'):
            with self.subTest(text=text):
                self.assertTrue(self.audit(text)[0])
        self.assertEqual(self.audit('cmd = [str(HERE / "host-tool"), "keys"]\n' + tried % 'cmd'), ([], []))

    def test_code_in_a_string_is_reported_on_the_strings_own_line(self):
        call = 'subprocess.run([sys.executable, "-c", "import os\\nimport json\\nimport helper"])'
        bad, _ = self.audit('import json\n' + call)
        self.assertIn(":2 ->", bad[0])
        bad, optional = self.audit(call + '\nopen("x")  # public-deps: optional — something else\n')
        self.assertEqual((len(bad), optional), (1, []))
        bad, optional = self.audit('# public-deps: optional — the caller handles it\n' + call + '\n')
        self.assertEqual((bad, len(optional)), ([], 1))
        self.assertTrue(self.audit('subprocess.run([sys.executable, "-c", "x = 1\\nimport helper"])\n')[0])

    def test_a_folder_joined_the_other_ways(self):
        self.files.update({"modules/sample/bin/host-tool", "modules/peer/bin/ptool"})
        for path in ('os.path.join(HERE, "host-tool")', 'HERE.joinpath("host-tool")', 'Path(__file__).with_name("host-tool")',
                     'str(HERE) + "/host-tool"', '"%s/host-tool" % HERE', 'MODS / "peer" / "bin" / "ptool"'):
            with self.subTest(path=path):
                self.assertTrue(self.audit('load_source("x", str(%s))\n' % path)[0])
        self.assertEqual(self.audit('(HERE / "host-tool" / "notes.txt").read_text()\n'), ([], []))   # a folder of that name

    def test_submodules_copies_and_writes(self):
        self.files.update({"modules/sample/lib/pkg/__init__.py", "modules/sample/lib/pkg/sub.py", "modules/sample/bin/host-tool"})
        self.assertIn("pkg/sub.py", "".join(self.audit('from pkg import sub\n', ["modules/sample/lib/pkg/__init__.py"])[0]))
        for call in ("copy", "copy2", "copyfile", "copytree"):
            with self.subTest(call=call):
                self.assertTrue(self.audit('shutil.%s(str(HERE / "host-tool"), dst)\n' % call)[0])
        for text in ('shutil.copy2(src, HERE / "host-tool")\n', 'open(HERE / "lib/helper.py", "w").write(x)\n',
                     '(HERE / "lib/helper.py").open("a")\n'):
            with self.subTest(text=text):
                self.assertEqual(self.audit(text), ([], []))
        self.assertTrue(self.audit('open(HERE / "lib/helper.py", "r")\n')[0])

    def test_a_handler_that_ends_the_program_is_no_fallback(self):
        text = 'try:\n    import helper\nexcept ImportError:\n    print("needs helper")\n    %s\n'
        for leave in ('sys.exit(2)', 'os._exit(1)', 'sys.exit("no helper")', 'raise'):
            with self.subTest(leave=leave):
                self.assertTrue(self.audit(text % leave)[0])
        self.assertEqual(self.audit(text % 'sys.exit(0)'), ([], []))

    def test_presence_inside_an_expression(self):
        bound = 'p = HERE / "lib/helper.py"\n'
        for use in ('x = p.read_text() if p.is_file() else ""', 'p.is_file() and open(p)', 'not p.is_file() or open(p)'):
            with self.subTest(use=use):
                self.assertEqual(self.audit(bound + use + '\n'), ([], []))
        for use in ('x = "" if p.is_file() else p.read_text()', 'p.is_file() or open(p)', 'open(p) and p.is_file()'):
            with self.subTest(use=use):
                self.assertTrue(self.audit(bound + use + '\n')[0])

    def test_words_that_start_a_command(self):
        self.files.add("modules/sample/bin/host-tool")
        run = '"$B/host-tool" keys'
        for text in ('env -u X ' + run, 'env -i ' + run, 'env -u X A=1 ' + run, 'while %s; do :; done' % run, 'until %s; do :; done' % run,
                     'if x; then :; elif %s; then :; fi' % run, 'nohup %s &' % run, 'timeout 5 ' + run, 'exec env A=1 nohup ' + run,
                     'out=$("$B/host-tool" "$T/x")', 'out="$("$B/host-tool" "$T/x")"', 'out=$(wrapped "$B/host-tool" keys)', '"$B"/host-tool keys'):
            with self.subTest(text=text):
                self.assertTrue(self.audit(text + '\n(\n')[0])

    def test_an_if_in_another_language_opens_no_guard(self):
        use = 'if [ -f "$B/../lib/setup.sh" ]; then\n%s\nfi\n. "$B/../lib/setup.sh"\n'
        for body in ("python3 -c '\nif x:\n    pass\n'", "awk '{\nif (x) y\n}'", 'python3 -c "\nif x:\n    pass\n" "$T/x"'):
            with self.subTest(body=body):
                self.assertEqual(len(self.audit(use % body)[0]), 1)
        bad, _ = self.audit("python3 -c '\nimport json\n' && . \"$B/../lib/setup.sh\"\n(\n")   # the word's own last line goes on
        self.assertIn(":3 ->", bad[0])

    def test_scratch_is_the_assigned_word_alone(self):
        use = '\n. "$D/../lib/setup.sh"\n(\n'
        for text in ('D="$(pwd)" && mkdir -p "$T/x"', 'D="$(pwd)"   # beside "$T"', 'export D="$X/lib" S="$T/s"', 'D="$T/x" run'):
            with self.subTest(text=text):
                self.assertTrue(self.audit(text + use)[0])
        for text in ('D=$(mktemp -d)', 'D="$(cd "$(mktemp -d)" && pwd -P)"', 'export S="$X/s" D="$T/x"'):
            with self.subTest(text=text):
                self.assertEqual(self.audit(text + use), ([], []))

    def test_a_shell_skip_proves_what_follows_it(self):
        use, test = '. "$B/../lib/setup.sh"\n(\n', '[ -f "$B/../lib/setup.sh" ]'
        absent = 'if [ ! -f "$B/../lib/setup.sh" ]; then'
        for text in (absent + ' echo skip; exit 0; fi\n', absent + '\n  echo skip\n  exit 0\nfi\n', test + ' || exit 0\n',
                     test + ' || { echo skip; exit 0; }\n'):
            with self.subTest(text=text):
                self.assertEqual(self.audit(text + use), ([], []))
        for text in (absent + ' echo skip; fi\n', test + ' || echo skip\n', absent + '\n  if x; then\n    exit 0\n  fi\nfi\n',
                     'f() {\n  %s || return 0\n}\n' % test):
            with self.subTest(text=text):
                self.assertTrue(self.audit(text + use)[0])

    def test_a_script_known_by_its_first_line_alone(self):
        self.caller = "modules/sample/node/link"
        self.files.add(self.caller)
        self.assertTrue(self.audit('#!/usr/bin/env bash\n. "$B/../lib/setup.sh"\n')[0])
        self.assertEqual(self.audit('. "$B/../lib/setup.sh"\n'), ([], []))

    def test_text_that_looks_like_a_heredoc_hides_nothing_after_it(self):
        for line in ("printf '<<<<<<< HEAD\\n'", 'cat <<< word', "printf 'cat <<EOF\\nx\\n'", 'echo $(( 1 << n ))', '# <<EOF'):
            with self.subTest(line=line):
                self.assertTrue(self.audit(line + '\nsource "$B/../lib/setup.sh"\nfi\n')[0])

    def test_a_heredocs_opening_line_is_read(self):
        bad, _ = self.audit('#!/usr/bin/env bash\npython3 - "$B/../lib/setup.sh" <<\'PY\'\nimport json\nPY\nfi\n')
        self.assertEqual(len(bad), 1)
        self.assertIn(":2 ->", bad[0])

    def test_presence_guards_as_they_are_written(self):
        here = '(HERE / "lib/helper.py").is_file()'
        for text in ('if %s and x:\n    import helper\n' % here,
                     'if os.path.isfile(HERE / "lib/helper.py"):\n    import helper\n',
                     'have = %s\nif have:\n    import helper\n' % here,
                     'for x in y:\n    if not %s:\n        continue\n    import helper\n' % here,
                     '@unittest.skipIf(not %s, "private")\ndef test_a():\n    import helper\n' % here):
            with self.subTest(text=text):
                self.assertEqual(self.audit(text), ([], []))
        self.assertTrue(self.audit('for x in y:\n    if %s:\n        continue\n    import helper\n' % here)[0])
        self.assertTrue(self.audit('@unittest.skipIf(%s, "private")\ndef test_a():\n    import helper\n' % here)[0])
        test, use = '[ -f "$B/../lib/setup.sh" ]', 'source "$B/../lib/setup.sh"'
        for text in ('%s && %s\nfi\n' % (test, use),
                     'if ! %s; then\n  :\nelse\n  %s\nfi\n(\n' % (test, use),
                     'if [ -f "$B/x" ]; then\n  :\nelif %s; then\n  %s\nfi\n(\n' % (test, use)):
            with self.subTest(text=text):
                self.assertEqual(self.audit(text), ([], []))
        for text in ('%s && echo x; %s\nfi\n' % (test, use),
                     'if ! %s; then\n  %s\nfi\n(\n' % (test, use),
                     'if %s; then\n  :\nelif [ -f "$B/x" ]; then\n  %s\nfi\n(\n' % (test, use)):
            with self.subTest(text=text):
                self.assertTrue(self.audit(text)[0])

    def test_a_peers_tool_from_the_modules_root(self):
        self.files.add("modules/peer/bin/tool")
        self.files.add("modules/other/bin/tool")
        for text in ('"$M/../peer/bin/tool" list\nfi\n', 'python3 "$M/../peer/bin/tool" list\nfi\n'):
            with self.subTest(text=text):
                self.assertIn("modules/peer/bin/tool", "".join(self.audit(text)[0]))

    def test_python_that_does_not_parse_is_no_clean_answer(self):
        self.caller = "modules/sample/bin/caller.py"
        self.files.add(self.caller)
        self.assertIn("does not parse", self.audit('import helper\nx = = 1\n')[0][0])
        self.caller = "modules/sample/bin/caller"
        for body in ('import helper\nx = $1\n', 'import helper\n$1 $2 = (\n', 'from helper import x\n$(cat y z) = (\n'):
            with self.subTest(body=body):
                self.assertTrue(self.audit('python3 - <<EOF\n' + body + 'EOF\nfi\n')[0])
        self.assertEqual(self.audit('cat > "$T/x" <<EOF\nimport helper is a sentence\nEOF\nfi\n'), ([], []))

    def test_annotated_constants_and_modules_loaded_by_name(self):
        for text in ('P: Path = HERE / "settings/reasons.json"\nP.read_text()\n', 'importlib.import_module("helper")\n',
                     '__import__("helper")\n', 'from . import helper\n'):
            with self.subTest(text=text):
                self.assertTrue(self.audit(text)[0])
        self.assertEqual(self.audit('try:\n    importlib.import_module("helper")\nexcept ImportError:\n    pass\n'), ([], []))

    def test_a_fixture_name_lasts_as_long_as_its_assignment(self):
        use = 'source "$B/../lib/setup.sh"\nfi\n'
        self.assertEqual(self.audit('B="$T/bin"\n' + use), ([], []))
        for text in ('B="$T/bin"\nB="$REAL"\n', '(export A=1; B="$T/bin"; run)\n', 'f() { B="$T/bin"; run; }\n',
                     'f() {\n  B="$T/bin"\n}\n', '(\n  B="$T/bin"\n)\n'):
            with self.subTest(text=text):
                self.assertTrue(self.audit(text + use)[0])
        self.assertEqual(self.audit('T="$(mktemp -d)"\nB="$T/bin"\n' + use), ([], []))

    def test_a_file_that_names_nothing_unlisted_is_not_parsed_for_it(self):
        self.assertEqual(self.audit('x = = 1\n'), ([], []))

    def test_class_decorator_and_module_exit_guard_what_follows(self):
        guard = '@unittest.skipUnless((HERE / "lib/helper.py").is_file(), "private")\nclass T:\n'
        self.assertEqual(self.audit(guard + '    def test_a(self):\n        import helper\n'), ([], []))
        self.assertTrue(self.audit(guard + '    import helper\n')[0])   # the class's own body runs all the same
        leave = 'if not (HERE / "lib/helper.py").is_file():\n    %s\nimport helper\n'
        self.assertEqual(self.audit(leave % 'sys.exit(0)'), ([], []))
        self.assertTrue(self.audit(leave % 'print("absent")')[0])

    def test_outer_exception_handler_does_not_cover_a_later_function_call(self):
        for definition in ('def read():\n        import helper',
                           'async def read():\n        import helper',
                           'read = lambda: open("settings/reasons.json")'):
            with self.subTest(definition=definition):
                text = 'try:\n    %s\nexcept Exception:\n    pass\nread()\n' % definition
                self.assertTrue(self.audit(text)[0])
        self.assertEqual(self.audit('def read():\n    try:\n        import helper\n'
                                    '    except ImportError:\n        return None\n'), ([], []))

    def test_defaults_run_at_definition_before_a_skip_decorator(self):
        for definition in ('def read(data=open("settings/reasons.json")):\n    pass\n',
                           'def read(*, data=open("settings/reasons.json")):\n    pass\n',
                           'read = lambda data=open("settings/reasons.json"): data\n'):
            with self.subTest(definition=definition):
                self.assertTrue(self.audit(definition)[0])
                self.assertEqual(self.audit('try:\n    ' + definition.replace('\n', '\n    ').rstrip()
                                            + '\nexcept OSError:\n    pass\n'), ([], []))
        self.assertTrue(self.audit('@unittest.skipUnless((HERE / "settings/reasons.json").is_file(), "integration")\n'
                                   'def read(data=open("settings/reasons.json")):\n    pass\n')[0])

    def test_fixture_filename_is_not_a_read_of_the_module_source(self):
        self.assertEqual(self.audit('R="$T/repo"\ncat "$R/modules/sample/lib/setup.sh"\n'), ([], []))
        self.assertEqual(self.audit('data = T / "settings/reasons.json"\ndata.read_text()\n'), ([], []))

    def in_tests(self, text, name="t.sh"):
        self.caller = "modules/sample/tests/" + name
        self.files.add(self.caller)
        return self.audit(text)[0]

    def test_the_callers_own_loader(self):
        self.files.add("modules/sample/bin/host-tool")
        one = 'def load_bin(n):\n    return SourceFileLoader(n, str(HERE / n)).load_module()\n'
        self.assertIn("lib/helper.py", self.audit(one + 'load_bin("helper.py")\n')[0][0])
        self.assertIn("bin/host-tool", self.audit(one + 'load_bin("host-tool")\n')[0][0])
        two = 'def load_mod(n, p):\n    return SourceFileLoader(n, str(p)).load_module()\n'
        self.assertTrue(self.audit(two + 'load_mod("t", HERE / "host-tool")\n')[0])
        self.assertEqual(self.audit(two + 'load_mod("t", T / "host-tool")\n'), ([], []))
        copes = 'def load_bin(n):\n    if not (HERE / n).is_file():\n        return None\n    return load_source(n, str(HERE / n))\n'
        self.assertEqual(self.audit(copes + 'load_bin("helper.py")\n'), ([], []))
        self.assertEqual(self.audit(one + 'try:\n    load_bin("helper.py")\nexcept OSError:\n    pass\n'), ([], []))

    def test_a_failing_exit_proves_nothing_in_a_suite(self):
        read = '. "$B/../lib/setup.sh"\n'
        here = '[ -f "$B/../lib/setup.sh" ] || '
        for leave, proves in (("exit 1", False), ("{ echo FAIL; exit 2; }", False), ('exit "$rc"', False), ("exit 0", True),
                              ("{ echo SKIP; exit 0; }", True), ("return 0", True)):
            with self.subTest(leave=leave):
                self.assertEqual(not self.in_tests(here + leave + "\n" + read), proves)
        branch = 'if [ ! -f "$B/../lib/setup.sh" ]; then\n  exit %d\nfi\n' + read
        self.assertTrue(self.in_tests(branch % 1))
        self.assertFalse(self.in_tests(branch % 0))
        code = 'if not (HERE / "lib/helper.py").is_file():\n    %s\nimport helper\n'
        for leave, proves in (('raise SystemExit("missing")', False), ("sys.exit(1)", False), ("sys.exit(0)", True),
                              ('raise unittest.SkipTest("private")', True)):
            with self.subTest(leave=leave):
                self.assertEqual(not self.in_tests(code % leave, "t.py"), proves)
        self.caller = "modules/sample/bin/caller"   # a tool may refuse politely
        self.assertEqual(self.audit(here + "exit 1\n" + read), ([], []))

    def test_an_import_two_files_answer_names_both(self):
        self.files.update({"modules/sample/tests/helper.py", "modules/sample/tests/t.py"})
        self.assertEqual(public.references("modules/sample/tests/t.py", "import helper\n", self.files),
                         [(1, "modules/sample/lib/helper.py"), (1, "modules/sample/tests/helper.py")])
        self.assertEqual(public.references("modules/sample/tests/helper.py", "import helper\n", self.files),
                         [(1, "modules/sample/lib/helper.py")])

    def test_a_scratch_name_is_its_own_functions(self):
        read = 'def b():\n    p = HERE / "settings/reasons.json"\n    return p.read_text()\n'
        self.assertTrue(self.audit('def a():\n    p = T / "x"\n' + read)[0])
        self.assertTrue(self.audit('p = T / "x"\np = HERE\n(p / "settings/reasons.json").read_text()\n')[0])
        self.assertEqual(self.audit('p = T / "x"\ndef b():\n    return (p / "settings/reasons.json").read_text()\n'), ([], []))

    def test_an_exit_that_may_not_run_leaves_no_branch(self):
        text = 'if [ ! -f "$B/../lib/setup.sh" ]; then\n  %s\nfi\n. "$B/../lib/setup.sh"\n'
        for line in ("foo || { echo bad; exit 1; }", "(cd x; exit 0)", 'trap "rm -f x; exit 1" INT',
                     "case $x in a) echo; exit 0;; esac"):
            with self.subTest(line=line):
                self.assertTrue(self.audit(text % line)[0])
        for line in ("exit 0", "echo no; exit 0", "{ echo no; exit 0; }", 'echo "a; b"; return 0'):
            with self.subTest(line=line):
                self.assertEqual(self.audit(text % line), ([], []))

    def test_a_skip_inside_a_block_ends_with_the_block(self):
        read = '. "$B/../lib/setup.sh"\n'
        skip = '[ -f "$B/../lib/setup.sh" ] || exit 0\n'
        nested = 'if [ ! -f "$B/../lib/setup.sh" ]; then\nexit 0\nfi\n'
        for block in ('if [ "$X" = 1 ]; then\n%sfi\n', 'while foo; do\n%sdone\n', 'for x in a b\ndo\n%sdone\n'):
            for proof in (skip, nested):
                with self.subTest(block=block, proof=proof):
                    self.assertTrue(self.audit(block % proof + read)[0])
                    self.assertEqual(self.audit(block % (proof + read)), ([], []))
        self.assertEqual(self.audit(skip + 'for x in a b; do\n' + read + 'done\n'), ([], []))

    def test_a_background_jobs_loop_ends_at_its_done(self):
        read = '. "$B/../lib/setup.sh"\n'
        loop = 'for i in 1 2; do run "$i" & done; wait\n'
        self.assertEqual(self.audit('if [ ! -f "$B/../lib/setup.sh" ]; then\n' + loop + 'exit 0\nfi\n' + read), ([], []))
        self.assertTrue(self.audit(loop + 'f() {\n[ -f "$B/../lib/setup.sh" ] || return 0\n}\n' + read)[0])
        self.assertTrue(self.audit('for i in 1 2; do\n[ -f "$B/../lib/setup.sh" ] || exit 0\nrun & done\n' + read)[0])

    def test_a_skip_in_a_function_proves_nothing_for_the_block_around_it(self):
        read = '. "$B/../lib/setup.sh"\n'
        for scope in ('f() {\n[ -f "$B/../lib/setup.sh" ] || return 0\n%s}\n', '(\n[ -f "$B/../lib/setup.sh" ] || exit 0\n%s)\n',
                      'f() {\nif [ ! -f "$B/../lib/setup.sh" ]; then\nreturn 0\nfi\n%s}\n'):
            for block in ("if part_on 1; then\n%sfi\n", "for i in 1 2; do\n%sdone\n"):
                with self.subTest(scope=scope, block=block):
                    self.assertTrue(self.audit(block % (scope % "" + read))[0])
                    self.assertEqual(self.audit(block % (scope % read)), ([], []))

    def test_a_scope_gives_back_the_proofs_of_its_own_blocks(self):
        read, absent = '. "$B/../lib/setup.sh"\n', 'if [ ! -f "$B/../lib/setup.sh" ]; then\n%sfi\n'
        two_line = 'run() { env A=1 \\\n  bash "$B/../lib/setup.sh"; }\nrun\n'
        for text in ('if [ -f "$B/../lib/setup.sh" ]; then\n' + two_line + 'fi\nif other; then\n{ echo a\n  echo b\n} > "$T/f"\n' + read + 'fi\n',
                     absent % '(\necho skip\nexit 0\n)\n' + read, absent % 'note() {\necho skip\nreturn 0\n}\nnote\n' + read,
                     'f() (\n[ -f "$B/../lib/setup.sh" ] || exit 0\n)\n' + read):
            with self.subTest(text=text):
                self.assertTrue(self.audit(text)[0])
        self.assertEqual(self.audit(absent % '(\necho skip\n)\nexit 0\n' + read), ([], []))

    def test_an_interpreter_by_its_own_path(self):
        for run in ('/usr/bin/python3 "$B/../lib/helper.py"', 'exec /usr/bin/python3 "$B/../lib/helper.py" go',
                    '/bin/sh "$B/../lib/setup.sh"', 'x=$(/bin/bash $B/../lib/setup.sh)'):
            with self.subTest(run=run):
                self.assertTrue(self.audit(run + "\n")[0])

    def test_a_joined_name_of_any_ending(self):
        self.files.update({"modules/sample/tests/worker.js", "modules/sample/tests/role.yaml"})
        self.assertTrue(self.in_tests('node "$TD/worker.js"\n'))
        self.assertTrue(self.in_tests('node "$(dirname "$0")/worker.js"\n'))
        self.assertTrue(self.in_tests('(HERE / "role.yaml").read_text()\n', "t.py"))
        self.assertFalse(self.in_tests('echo "worker.js"\n'))

    def test_a_heredoc_written_inside_quotes_hides_nothing(self):
        read, real = '. "$B/../lib/setup.sh"\n', "cat <<'EOF'\n. \"$B/../lib/setup.sh\"\nEOF\n"
        for quoted in ('check "$(x "$(printf "python3 - <<\'EOF\'\\nprint(1)\\nEOF")")" 1\n',
                       "check 'a\nb <<EOF\nc' 1\n", 'check "a (it\'s # one\nb <<EOF\nc" 1\n', "# it's <<EOF\n", 'x=$((1<<EOF))\n'):
            with self.subTest(quoted=quoted):
                self.assertTrue(self.audit(quoted + read + real)[0])
        run = "python3 - <<'PY'\nimport helper\nPY\n"
        for before in ('', "echo it\\'s\n", 'x="${y:-it\'s}"\n', "x=$'it\\'s'\n", 'n=${#y} # it\'s\n', 'case $x in a) y;; esac\n'):
            with self.subTest(before=before):   # what stands before it leaves no quote open
                self.assertTrue(self.audit(before + run)[0])
                self.assertEqual(self.audit(before + real), ([], []))
        self.assertTrue(self.audit('x="$(' + run + ')"\n')[0])
        self.assertEqual(self.audit("cat <<A <<B\n" + read + "A\n" + read + "B\n"), ([], []))

    def test_the_shortcut_skips_no_file_the_reader_would_flag(self):
        self.files.update({"modules/sample/lib/pkg/__init__.py", "modules/sample/lib/pkg/sub.py",
                           "modules/sample/assets/page.html"})
        self.assertTrue(self.audit("from pkg import (\n    sub,\n)\n", ["modules/sample/lib/pkg/__init__.py"])[0])
        self.assertTrue(self.audit('(HERE / "assets" / "page.html").read_text()\n')[0])

    def test_external_imports_comments_and_private_callers(self):
        self.assertEqual(self.audit('import json\n# import helper\n'), ([], []))
        self.assertEqual(public.audit(self.root, self.files, set()), ([], []))

    def test_unread_source_is_not_clean(self):
        bad, _ = public.audit(self.root, self.files, {self.caller})
        self.assertEqual(len(bad), 1)
        self.assertIn("source does not read", bad[0])


if __name__ == "__main__":
    unittest.main()
