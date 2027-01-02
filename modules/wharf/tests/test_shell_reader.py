"""shell_reader, the small reader of shell text the checkpoint hook asks beside its own reading, and the hook's bound
(docs/hook-guard-gaps-redo-2026-12-24.md, S1 to S4).

Pure cases: a command in, the commands a shell would run out, or Unmodelled. Nothing is run, no disk, no network."""
import os
import shlex
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "hooks"))
import shell_reader as r  # noqa: E402

D = "python3 scripts/deploy.py x.yaml"
DW = D.split()
S = "S='cd x\nsudo reboot'; "
SW = "S=cd x\nsudo reboot"


def words(command):
    """Each command's words; an assignment, a mark or a keyword that stands alone is left out."""
    return [[w.value for w in c.words] for c in r.scan(command).cmds if c.words]


def why(command):
    """The reason `command` is left to main, or None when it is read."""
    try:
        r.scan(command)
        return None
    except r.Unmodelled as e:
        return str(e)


def runs(command):
    """The commands offers() gives for `command`, each substitution's before the command that holds it."""
    return [" ".join(o.words) for o in r.offers(command, "/s") if not o.anchored]


def redirs(command, cwd="/s"):
    """The redirect offers offers() gives for `command` in `cwd`, as `(typed, here)`."""
    return [(o.typed, o.here) for o in r.offers(command, cwd) if o.anchored]


class Reader(unittest.TestCase):
    def reads(self, table):
        for command, want in table:
            with self.subTest(command):
                self.assertEqual(words(command), want)

    def leaves(self, table):
        for command, reason in table:
            with self.subTest(command[:80]):
                self.assertEqual(why(command), reason)

    def test_held_group_13_read(self):
        self.reads([
            (f"x=${{line%% #*}}; {D}", [DW]),
            (f"echo start;>log {D}", [["echo", "start"], DW]),
            (f"true;2>/dev/null {D}", [["true"], DW]),
            (f"ls||</dev/null {D}", [["ls"], DW]),
            ("test -f a&&>/srv/x.plist", [["test", "-f", "a"]]),
            (S + 'ssh box "$S"', [["ssh", "box", "$S"]]),
            (S + 'eval "$S"', [["eval", "$S"]]),
            (S + 'bash -c "$S"', [["bash", "-c", "$S"]]),
            (S + 'echo "$S" | bash', [["echo", "$S"], ["bash"]]),
            (S + 'bash <<< "${S}"', [["bash"]]),
            (S + 'su r -c "$S"', [["su", "r", "-c", "$S"]]),
            ("ssh host 'uptime\nrm x'", [["ssh", "host", "uptime\nrm x"]]),
            (f"docker exec c sh -c 'ls\n{D}'", [["docker", "exec", "c", "sh", "-c", f"ls\n{D}"]]),
            (f"echo hi # {D}", [["echo", "hi"]]),
            (f"echo ${{x%% #*}} # {D}", [["echo", "${x%% #*}"]]),
            ("cat scripts/deploy.py |& head", [["cat", "scripts/deploy.py"], ["head"]]),
            ("cat scripts/deploy.py &> /tmp/x", [["cat", "scripts/deploy.py"]]),
            ("{ cat scripts/deploy.py; }; { ls; } | bash", [["cat", "scripts/deploy.py"], ["ls"], ["bash"]]),
            (S + 'git commit -m "$S"', [["git", "commit", "-m", "$S"]]),
            ("git commit -m 'x\nsudo reboot'", [["git", "commit", "-m", "x\nsudo reboot"]]),
            ("awk -F'\"|:' '{print $2}' f", [["awk", "-F\"|:", "{print $2}", "f"]]),
            ("awk '{print $1 | \"sort -u\"}' f", [["awk", '{print $1 | "sort -u"}', "f"]]),
            ("awk '$2 ~ /a|b/ {print}' f", [["awk", "$2 ~ /a|b/ {print}", "f"]]),
            ("cat f | xargs sed -n 5p", [["cat", "f"], ["xargs", "sed", "-n", "5p"]]),
            ("ssh host 'uptime\n# never reboot here\ndf -h'", [["ssh", "host", "uptime\n# never reboot here\ndf -h"]]),
            (f"cat <<EOF.x\nhi\nEOF.x\n{D}", [["cat"], DW]),
            ("ssh host \"$(cat <<'EOF'\nls\nreboot\nEOF\n)\"", [["ssh", "host", "$()"]]),
            ("cat <<-E\nx\nE", [["cat"]])])
        self.assertEqual([w.value for w in r.scan(S + "ls").cmds[0].assigns], [SW])

    def test_held_group_13_left_to_main(self):
        self.leaves([
            (f"f() {{ echo '{D}'; }}; f | bash", "an array, a function or a glob group"),
            ("x=($(sudo reboot))", "an array, a function or a glob group"),
            (f'cmd=({D}); "${{cmd[@]}}"', "an array, a function or a glob group"),
            ("local cmd=(sudo apt)", "an array, a function or a glob group"),
            ("case $x in\n  reboot) sudo reboot ;;\nesac", "case"),
            ("cat scripts/deploy.py; case $x in a) ls;; esac | bash", "case")])

    def test_every_other_reason(self):
        self.leaves([
            ("echo ${ ls; }", "a substitution"), ("echo ${|ls; }", "a substitution"),
            ("cat ${(e):-'$(ls)'}", "a substitution"),
            ("${x:-<(ls)}", "a substitution"), ('echo "${x#<(sudo reboot)}"', "a substitution"), ('echo "${x/b/>(ls)}"', "a substitution"), ("echo $[1+2]", "arithmetic"),
            ("((x++))", "arithmetic"), ("for ((;;)); do ls; done", "arithmetic"),
            ("ls ;; ls", "case"), ("esac", "esac"), ("function f { ls; }", "function"), ("select x in a; do ls; done", "select"),
            ("coproc ls", "coproc"), ("for x\nin a; do ls; done", "in"), ("ls @(a|b)", "an array, a function or a glob group"),
            ("(ls) (x)", "an array, a function or a glob group"), ("(ls) x", "words after a group or a test"),
            ("if a; then b; fi x", "words after a group or a test"), ("ls)", "a stray )"), ("ls; }", "a stray }"), ("(ls; }", "a stray }"),
            ("while a; do b; fi", "a stray fi"), ("(ls", "a group never closes"), ("if a; then b", "a group never closes"),
            ("{ ls }", "a } that opens nowhere"), ("echo 'a", "a quote never closes"), ('echo "a', "a quote never closes"),
            ("echo $'a", "a quote never closes"), ("echo ${x", "a ${ never closes"), ("echo ${x:-a\nb}", "a ${ never closes"),
            ("[[ -n a\n]]", "a [[ never closes"), ("[[ a # ]]", "a [[ never closes"), ("echo a >", "a redirect with no target"),
            ("echo > #x", "a redirect with no target"), ("echo > \\\n  \n", "a redirect with no target"), ("echo \\", "a backslash ends the text"),
            ("exec {fd}> f", "a redirect that names its descriptor"), (">f if a; then b; fi", "a keyword after a redirect"),
            (">f [[ a && b ]]", "a keyword after a redirect"), ("a 2147483648>f b", "a descriptor of two digits"),
            ("nice -n 10>f sudo x", "a descriptor of two digits"),
            ("for x do ls; done", "a for header"), ("for $x in a; do ls; done", "a for header"),
            ('echo "${x%\'}\'}"', "a single quote in a quoted ${"), ("echo $\\\n(ls)", "a $ before a continued line")])

    def test_a_substitution(self):
        self.reads([
            ('a "$(x)" b$(y)c `z` ""', [["a", "$()", "b$()c", "$()", ""]]), ("a <(x) b>(y) 2>(z)", [["a", "$()", "b$()", "2$()"]]),
            ("$(x) a", [["$()", "a"]]), ('a "${u:-$(x "}")}" ${u:-`x`}', [["a", "${u:-$()}", "${u:-$()}"]]), ("a $() $(<f) $( # c\n)", [["a", "$()", "$()", "$()"]]),
            ("[[ -n $(x) && -e <(y) || $z == \"`w`\" ]] && b", [["[[", "-n", "$()", "-e", "$()", "$z", "==", "$()", "]]"], ["b"]]),
            ("RANDOM=$(x) a >& \"$(y)\"", [["a"]]), ("for f in $(x); do a; done", [["a"]])])
        for command, want in (
                ("x=$(a; b | c) d", ["a", "b", "c", "d"]), ('a "$(b "$(c ")")")" e', ["c )", "b $()", "a $() e"]), ("a `b \\`c \\\\\\`d\\\\\\`\\``", ["d", "c $()", "b $()", "a $()"]),
                ("a > >(b) 2> \"$(c)\"", ["b", "c", "a"]), ("{ a; } > >(b)", ["a", "b"]), ("[[ $(a) =~ (x|y) ]] && b", ["a", "b"]),
                ("a $( (b) ) $( { c; } ) $(if d; then e; fi)", ["b", "c", "d", "e", "a $() $() $()"]), ("for x in $(a); do b; done", ["a", "b"]),
                ("m=${u:-$(sudo a)} b", ["a", "b"]), ("a '$(b)' \\$(c", None), ("a '$(b)' '`c`' \"\\$(d)\" \"\\`e\\`\"", ["a $(b) `c` $(d) `e`"]),
                ('x="`grep -c \\"a|reboot\\" f`"', ["grep -c a|reboot f"]), ('a `b \\"c d\\"`', ['b "c d"', "a $()"]), ("a $(b\\\n c)", ["b c", "a $()"]),
                ("a $(b)$(c) && d", ["b", "c", "a $()$()", "d"]), ("a $(time b) $(! c)", ["b", "c", "a $() $()"])):
            with self.subTest(command):
                self.assertEqual(None if why(command) else runs(command), want)

    def test_a_substitution_left_to_main(self):
        self.leaves([
            ("a $(b", "a substitution never closes"), ("a $(b # )", "a quote in a comment in a substitution"), ("a `b", "a substitution never closes"), ("a <(b; (c)", "a substitution never closes"),
            ("a $(b # it's\n)", "a quote in a comment in a substitution"), ('a "$(b # \\\n)\nc)"', "a quote in a comment in a substitution"),
            ("a <(b # x\\\\\n)\nc)", "a quote in a comment in a substitution"),   # bash 3.2 runs c, here and in the next five
            *((x % r'`b \"d;c;\"`', "a backslash in a backtick pair in a ${") for x in (
                'a "${x:-%s}"', 'a "${x%%%s}"', 'a "${x:-"%s"}"', 'a "${x:-${y:-%s}}"', 'a ${x:0:"%s"}')), ("a $(b))", "a stray )"), ("a $( { b )", "a stray )"), ("a $(b; (c)", "a substitution never closes"),
            ("a $(case $x in b) c;; esac)", "case"), ("a `f() { b; }`", "an array, a function or a glob group"), ("a &>(b)", "a redirect with no target"), ("a >>(b)", "a redirect with no target"),
            *((f'a "${{x:-"`{x}`"}}"', "a backslash in a backtick pair in a ${") for x in (r"b \;c;", r"b \|c", r"b \&c", r"b \'x';c;'y\'", r"x=1\ c", "x=1\\\tc", r"b;\(c\)", r"\! c", r"b 'a\.c'", r"b \\\;c")),   # and here
            ("$(a)=x b", "a program after a ="), ("$(a)$'\\x41'", "an escape in $'…'"), ("m[$(a)]=1 b", "a subscript"), ("a $m[$(b)]", "a subscript"), ("a >& '$(b)'$(c)", "a quoted substitution the shell may run"),
            ("[[ '$'$(a)'(b)' -eq 1 ]]", "a quoted substitution the shell may run"), ("[[ func$(a)tions[ls]=5 -eq 5 ]]", "a table of what names run")])
        for command, want in ((r'a "${x:-$(e "`b \"d;c;\"`")}"', ["b d;c;", "e $()", "a ${x:-$()}"]), ("a $(b # \\x\n)", ["b", "a $()"]),   # the shells agree
                              ("a `b # x\\\n'\nc #'`", ["b", "c", "a $()"]), ('a "`b # x\\\n\'\nc #\'`"', ["b", "c", "a $()"]), ("a `b # x\\\nc`", ["b", "a $()"]),
                              ("a `'b\\\n' x`", ["b x", "a $()"]), ("a `b # x\\\\\nc`", ["b", "c", "a $()"]), ('a "${x:-"`b \\`c\\` \\$y \\\\\\\\\\\nd`"}"', ["c", "b $() $y \\d", 'a ${x:-"$()"}']),
                              (r'a "${x:-`b`}`b \"d;c;\"`"', ["b", "b d;c;", "a ${x:-$()}$()"])):
            self.assertEqual(runs(command), want, command)
        self.assertEqual(runs("${u:-$(a '$(' \"it's\" '{ x; }')} b '$' >& ${v:-$(c 'functions[ls]')}"),   # what a substitution holds is no text of its holder
                         ["a $( it's { x; }", "c functions[ls]", "${u:-$()} b $"])

    def test_a_substitution_the_shells_read_apart(self):
        """Where bash 3.2 or zsh runs a c, or gives b another argument, and a plain reading has neither."""
        self.leaves([
            *((c, "a $'…' in a substitution in a ${") for c in (
                """a "${u:-$(b $'x;c;')}\"""", """v="${u:=$(b $'x\\nc')}\"""", """a "${u:-$(b; $(d $'x;c'))}\"""", """a "${u:-$(b <(d $'x;c'))}\"""")),
            *((c, "a } in a substitution in a ${") for c in (
                """a "${u:-$(b {} '"|c "')}\"""", """a "${u:-$({ b; } ; d '"|c "')}\"""", """a "${u:-$(b $(d {x,y}) '"|c "')}\"""")),
            *((c, "a quote in a comment in a substitution") for c in ("a ${u:-$(b # } | c\n)}", "v=${u:-$(b # {w} & c\n)}")),
            *((c, "a brace list in a quoted substitution") for c in (
                """a "$(b "{x'"',";c;"}"\\')\"""", """a "$("{b" "x,"c d"}")\"""", """a "$("{b"; "x,"c d"}")\"""", """a "`b "{x'"',"\nc\n"}' `\"""", """a > "$("{b" "{x},"c d"}")\"""",
                """a "$(b "{$,x}(c)")\"""", """a "$(b "{x,$}(c)")\"""", """a "`b "x{$,y}(c) z"`\"""", """a "$("{b`e # }`" "x,"c d"}")\"""",
                """a "$("{b" "x,"c d"$(e {)}")\"""", """a "$(b "{a..Z}c #"'"`"'\\' )\"""", """a "$(b {'"{x\\',y'; c 'z\\'})\"""", "a <(b {#,x}'\nc\n')", "a <(b {x,#}'\nc\n')",
                "a <({ e a,c x; })", "a >({ b ,c x; })", 'a "$(d <({ e a,c x; }))"', "a <({ b\n,c x; })")),
            *((c, "backslashes behind a $( in a backtick pair") for c in (r"a `b $(\\\\c x)`", r'a "`b $(\\\\c x)`"', r"a `b $(d $(\\\\c x))`",
                "a `b $(\\\n\\\\\\\\c x)`", "a `b $\\\n(\\\\\\\\c x)`")),
            *((c, "a # behind a blank in a substitution") for c in ("a \"$(b \\ #'\n) $(c)')\"",)),
            *((c, "a ) or a # in a ${ in a substitution") for c in ("""a "$(b ${z%)} '$(c)')\"""", "a \"$(b ${z% #} '\n) $(c)')\"", "a \"$(b ${z%\\ #} '\n) $(c)')\"")),
            *((c, "a $$ in a substitution") for c in ("""a `b "$$[']" ']"; c #'`""", 'a $($$"c" x)', 'a <($$"c" x)', """a `b "$$(')" ')"; c #'`""", """a $(b "$$(')" ')"; c #')""")),
            *((c, "a backslash behind a redirect in a backtick pair") for c in (
                r"a `v=1>\\c`", r'a "`v=1>\\c y`"', r"a `b x<\\y`", r"a `b x>\$c d`", r"a `b x>\`c\` d`", r'a "`v=1>\"c\" y`"', r"a `v=1<1\\c y`", r"a `2&\\c`", "a `v=1>\\\n\\\\c`"))])
        self.assertEqual([runs(c) for c in (
            'a "${u:-$(b +%s)}"', """IFS=$'\\n' a $(b $'\\t') {}""", """a "$(b '{"x": "y", "z": 1}' "{\\"x\\": 1, \\"y\\": 2}" "{x,y}")\"""", 'a "${u:-$(b ${w:-x} "}")}"', r"a `b '\\$' >c 2>&1`")],
            [["b +%s", "a ${u:-$()}"], ["b \t", "a $() {}"], ['b {"x": "y", "z": 1} {"x": 1, "y": 2} {x,y}', "a $()"], ["b ${w:-x} }", "a ${u:-$()}"], [r"b \$", "a $()"]])
        for command, want in (("a <(b '{x, y}' f) <(c \"{print $1, $2}\" g) <(d {x,y})", ["b {x, y} f", "c {print $1, $2} g", "d {x,y}", "a $() $() $()"]),
                              ('a "$$(b)" $$"c"', ["a $$(b) $$c"]), ("a <({ b ../x; c; }) <( { d x,y; e; } )", ["b ../x", "c", "d x,y", "e", "a $() $()"]),
                              ('a <(b {"x","y"}; c)', ['b {x,y}', "c", "a $()"]), ("a <(b $(d {x,y} e; { f 1,2; }))", ["d {x,y} e", "f 1,2", "b $()", "a $()"]),
                              (r'a "$(b "${f%)}" ${f%\)} \  # c' "\n)\"", [r"b ${f%)} ${f%\)}  ", "a $()"]), ('a $(b "$$ (c)")', ["b $$ (c)", "a $()"]), (r"a `b $(\\c)`", ["c", "b $()", "a $()"])):
            self.assertEqual(runs(command), want, command)

    def test_a_sum(self):
        self.reads([("a $((1+2)) x$(( (n + ${m}) * 3 << 2 ))y \"$((16#ff & $#))\" $((n>1?2:3))", [["a", "$()", "x$()y", "$()", "$()"]]),
                    ("i=$((i+1)); [[ $((i % 2)) -eq 0 ]] && b", [["[[", "$()", "-eq", "0", "]]"], ["b"]])])
        self.leaves([(c, "arithmetic") for c in ("a $((b) | (c))", "a $((1 + $(b)))", "a $((`b`))", "a $((m['$(b)']))", "a $((1", "a $(((((1)))))", "a $((1\n+2))", "a $((1 <(b)))")])
        self.leaves([("a $((BASH_CMDS=5)); 0", "a table of what names run")])

    def test_a_quoted_substitution_the_shell_runs(self):
        self.leaves([(c, "a quoted substitution the shell may run") for c in (
            "cat ${x:'m[$(x)]'}", "cat ${x:$'m[$(x)]'}", 'cat ${x:"m[\\$(x)]"}', "cat ${x:'m[`x`]'}",
            "[[ ${z:-'n[$'\\(x\\)]} -eq 1 ]]", "[[ -v ${z-n[\\$'(x)]'} ]]", 'cat ${HOME:n[\\$"(x)]"}', "cat >& ${x:-log\\$\\(x\\)}",
            '[[ "${x:-m[\\$}(y)]" -eq 1 ]]', "[[ 'm[$'\"(x)]\" -eq 1 ]]", "make >& 'log<(x)'", "make >& a\\>\\(x\\)", "make >& '${ x; }'",
            "make >& 'log$(sudo reboot)'", 'make 1>& "log\\$(x)"', "make >& 'a`x`'", "[[ 'x[$(sudo reboot)]' -eq 1 ]]", "[[ -v 'x[$(x)]' ]]",
            "[[ 'x[`x`]' -lt 1 ]]", '[[ ${u:-"m[\\$\\\n(x)]"} -eq 1 ]]', 'make >& ${u:-"\\$\\\n(x)"}', "[[ 'm[$\\\n(x)]' -eq 1 ]]",
            "[[ m['$'(x)] -eq 1 ]]", "[[ m[\\$(x)] -eq 1 ]]", '[[ 1 -lt "m[\\$"(x)] ]]', '[[ m[$"(x)"] -eq 1 ]]', "make >& ${x/a/'{$,b}(y)'}",
            "make >& '<{a,(y)}'", "make >& '>{b,(sudo reboot)}'", "make 1>& '{a,$}{c,(y)}'", "make >& '{a,<}{(y),b}'", "make >& ${x/a/'<{a,(y)}'}")])
        self.reads([("[[ $ip =~ ^([0-9]{1,3}\\.){3}[0-9]+$ ]] && a", [["[[", "$ip", "=~", "^", "[0-9]{1,3}.", "{3}[0-9]+$", "]]"], ["a"]]),
                    ('a >& "$log" b >& ${x}.log 2>&1', [["a", "b"]])])
        self.reads([("echo '$(x)' > '$(x)'", [["echo", "$(x)"]]), ("[[ $x -eq '1' ]]", [["[[", "$x", "-eq", "1", "]]"]])])

    def test_a_subscript_inside_braces(self):
        self.leaves([(c, "a subscript") for c in ("cat ${m['$(sudo reboot)']}", "cat ${m[}'$(x)']}", "cat ${m[')'}'$(x)']}", "cat ${m[']'}'$(x)']}",
                                                  "cat ${m[$'$(x)']}", "cat ${#m[\\$(x)]}", 'cat "${!m[\'x\']}"')])
        for typed in ("${m[@]}", "${#m[*]}", "${m[$i + 1]}", "${m[${#m[@]}-1]}", "${m[${i}]}", '${m["$k"]}', '"${m["$k"]:-x}"', "${m[1]%.*}"):
            with self.subTest(typed):
                self.assertEqual(words(f"echo {typed}; ls"), [["echo", typed.strip('"') if typed[0] == '"' else typed], ["ls"]])

    def test_a_subscript_after_a_bare_name(self):   # zsh evaluates it
        self.leaves([(f"cat {c}", "a subscript") for c in ("$x['$(y)']", "$x['`y`']", "$#x['$(y)']", "$~x['$(y)']", "$?['$(y)']", "$$['$(y)']",
                                                           ">f$x['$(y)']", "$m[ 1 ]", "$m[1;y]", "$m[(r)a]",
                                                           "$é['$(y)']", "\"$x[\"'$(y)'\"]\"", '"$x[m[\\$(y)]]"', '"$x[\\$(y)]"')])
        self.leaves([(f"cat {c}", "a continued line inside a name") for c in (
            '"$x\\\n["\'$(y)\'"]"', '"$x\\\n\\\n[m[\\$(y)]]"', '"$x\\\ny[m[\\$(y)]]"', '"$#\\\nx[m[\\$(y)]]"', '"$~\\\nx[m[\\$(y)]]"')])
        self.reads([('cat "$x\\\n y" "$x\\\n"', [["cat", "$x y", "$x"]])])
        self.reads([("a $m[1] $m[$x] $m[${#m}] $m[1,-1] $m[\"$k\"]", [["a", "$m[1]", "$m[$x]", "$m[${#m}]", "$m[1,-1]", "$m[$k]"]]),
                    ("a \"$x[1] $m[$i] $x\" ${x}[1] $x\\['$(y)']", [["a", "$x[1] $m[$i] $x", "${x}[1]", "$x[$(y)]"]])])

    def test_a_modifier_after_a_bare_name(self):   # zsh's `:F:…:` evaluates what it holds
        self.leaves([(c, "a quoted substitution the shell may run") for c in (
            "cat $x:F:'m[$(y)]':h", 'cat "$x[1]:F:m[\\$(y)]:h"', "cat $m[${m[1]}]:F:'m[$(y)]':h", "cat $#x:h:F:'m[$(y)]':h", "cat $~x:s/a/b/:gF:'m[`y`]':h",
            "cat >$x:F:'m[$(y)]':h", "z=$x:F:'m[$(y)]':h", "for f in $1:F:'m[$(y)]':h; do a; done", 'cat "$x:\\\nF:m[\\$(y)]:h"')])
        self.reads([("cat $PWD:/Files \"$h:$x:F\" $x:h '$x:F $(y)' $x'$(y)'", [["cat", "$PWD:/Files", "$h:$x:F", "$x:h", "$x:F $(y)", "$x$(y)"]])])

    def test_a_modifier_that_writes_a_dollar(self):   # zsh's `:s/1/\$/`, in a value it evaluates
        self.leaves([(c, "a quoted substitution the shell may run") for c in (
            "for SECONDS in 'path['$n:s/1/\\$/'(x)]'; do a; done", "SECONDS='path['$n:s/1/\\$/'(x)]' a", "SECONDS='path['${n:s/1/\\$/}'(x)]' a",
            "[[ 'path['$n:s/1/\\$/'(x)]' -eq 1 ]] && a", "SECONDS='path['$n:ws/1/\\$/'(x)]'", "SECONDS='path[$'$n:s/1/\\(/'x)]'", "SECONDS='path['${n:&}'(x)]'")])
        self.reads([("a ${x:s/a/b/} ${x:0:3} $f:s/a/b/", [["a", "${x:s/a/b/}", "${x:0:3}", "$f:s/a/b/"]]),
                    ('[[ $x =~ ^(a|b)$ && "${y:start:1}" == c ]] && d', [["[[", "$x", "=~", "^", "a", "b", "$", "${y:start:1}", "==", "c", "]]"], ["d"]])])

    def test_a_program_after_an_equals_sign(self):   # zsh runs it, bash finds none
        self.leaves([(c, "a program after a =") for c in (
            "=sudo reboot", "''=sudo reboot", '"\\\n"=sudo reboot', "x=1 $''\"\"=sudo reboot", "x=1 =sudo reboot", 'a | ="sudo" reboot')])
        self.reads([("\\=x a", [["=x", "a"]]), ("[ a == b ]", [["[", "a", "==", "b", "]"]]), ("x= y", [["y"]])])
        self.leaves([(c, "a program after a =") for c in (   # what leaves nothing hides the `=`, and a `${…}` may hold it
            "${:-}=x a", "$u=x a", '"${u}"=x a', '"$*"=x a', "n=1 ${n#1}=x a", 'a | "${u:-""}"=x b', "$u[1]=x a", "$~u=x a", "$u:t=x a", '${u%"}"}=x a',
            "${${u}}=x a", "${u:-=x} a", "${n/1/=x} a", "${u:==x} a", "${u:-${u:-=x}} a")])
        self.leaves([(c, "a program after a =") for c in (   # a quote in a quote, or behind a flag, hides no `=`; a quoted one raises too
            "${u#\"'\"}=x${u#\"'\"} a", '"${u%"\'"}"=x"${u%"\'"}" a', "${u:+\"'\"}=x${u:+\"'\"} a", "${u#$'\\''}=x${u#$'\\''} a",
            "$u'=x' a", "$u\\=x a")])
        self.reads([('"${u:=x}" a', [["${u:=x}", "a"]]), ("${u:=x} a", [["${u:=x}", "a"]]), ("$=u a", [["$=u", "a"]]), ("$u/x --a=b", [["$u/x", "--a=b"]]),
                    ("a $u=x ${u:-=x}", [["a", "$u=x", "${u:-=x}"]])])

    def test_a_flag_with_no_name(self):   # zsh makes nothing of `$~`, and reads `$~$$m[` as `$~$`, then `$m[`
        self.leaves([(c, "a flag with no name") for c in (
            "sudo$~ reboot", 'su$~""do reboot', 'sudo"$=" reboot', "sudo$^ reboot", "$~ sudo reboot", "a > f$~", "a > f$~{u}", "sudo$~^= reboot",
            "$~''=x a", '$^""=x a', "a | time $~''=x b", "a $~$$m['$(y)']", "a $#$$m['$(y)']", "a $=$$m['$(y)']", "a $^$$m['$(y)']", "a $=~$$m['$(y)']",
            "a $#$$$$m['$(y)']", "z=$~$$m['$(y)']", "a >$+$$m['$(y)']")])
        self.reads([("a $~x $=x $#x $# $+x $$x $~@ \"^b$\" 'c$~' 'x$^'", [["a", "$~x", "$=x", "$#x", "$#", "$+x", "$$x", "$~@", "^b$", "c$~", "x$^"]])])
        self.leaves([(c, "a flag with no name") for c in (   # an empty list behind a `$^` takes the word with it
            "x$^@ sudo reboot", 'x"$^@" y', "x$~^* y", "x$^argv y", "typeset -a z; x$^z y", "sudo x$^@ y", "a $^x")])

    def test_a_comment_character_of_the_texts_own(self):   # zsh's histchars: its `#` may be another
        self.leaves([(c, "a comment character of the text's own") for c in (
            "histchars='!^@'\na # ; sudo reboot", "HISTCHARS=x a", "for histchars in x; do a; done", ": ${histchars::=x}", "export histchars=x\na # ; b")])
        self.leaves([(f"{c}\na # ; sudo reboot", "a comment character of the text's own") for c in (   # the name in pieces, where arithmetic sets it
            "[[ hist''chars=5 -eq 5 ]]", "SECONDS=hist''chars=5", "[[ hist${u}chars=5 -eq 5 ]]", "path[hist${u}chars=5]=1", "a $path[hist${u}chars=5]",
            'a "$path[hist${u}chars=5]"', "for SECONDS in hist''chars=5; do a; done", "[[ HIST$u:lCHARS=5 -eq 5 ]]")])
        self.reads([("a hist''chars", [["a", "histchars"]])])

    def test_a_name_past_ascii(self):   # zsh takes marks and digits that `\w` leaves out
        self.leaves([(c, "an assignment to zsh alone") for c in ("\u0e01\u0e31=1 x a", "x\u0e31+=1 x a", "\uff11=1 x a", "x\u24d0[1]=1 x a")])
        self.leaves([(c, "a subscript") for c in ("cat $x\u0e31['$(y)']", "cat \"${x\u0e31[}\"'$(y)'\"]}\"", "x\u0e31[ # ]=1 y")])
        self.leaves([("a {x\u0e31}>f b", "a redirect that names its descriptor"), ("cat $x\u0e31:F:'m[$(y)]':h", "a quoted substitution the shell may run"),
                     ('cat "$x\u0e31\\\n[m[\\$(y)]]"', "a continued line inside a name")])
        self.reads([("a \u201cx\u201d \u2014 x\u0e31=1 $x\u0e31", [["a", "\u201cx\u201d", "\u2014", "x\u0e31=1", "$x\u0e31"]])])

    def test_what_an_empty_quote_hides_in_braces(self):   # zsh takes the flags and the subscript behind it
        self.leaves([(f"cat {c}", "a subscript") for c in (
            "\"${\"\"m[}\"'$(x)'\"]}\"", "\"${[}\"'$(x)'\"]}\"", "\"${#[}\"'$(x)'\"]}\"", "\"${\"\"#m[}\"'$(x)'\"]}\"", "\"${\"\\\n\"m[}\"'$(x)'\"]}\"",
            "\"${${m}\"\"[}\"'$(x)'\"]}\"", "\"${\"${m}\"\"\"[}\"'$(x)'\"]}\"", "${\"\"~u:-'*(+y)'}", "${''~u:-'*(+y)'}", "${\"\"^~u:-'*(+y)'}")])
        self.leaves([(f"cat {c}", "a subscript") for c in (   # a flag or a `[` inside the quote, and a backslash behind the inner one
            "\"${\"^\"m[}\"'$(x)'\"]}\"", "\"${\"~\"#m[}\"'$(x)'\"]}\"", "${\"~\"u:-'*(+y)'}", "${\"=\"~u:-'*(+y)'}", "\"${\"m[\"}\"'$(x)'\"]}\"", "${\"[\"}'$(x)'\"]\"",
            "${${m}\\[}'$(x)'\"]\"", "${\"${m}\"\\[}'$(x)'\"]\"", "${\"${m}[\"}'$(x)'\"]\"")])
        self.reads([("a \"${\"$x\"}\" ${\"${x}\":-b} ${\"${x[1]}\"%.*} ${${x}%.*}", [["a", '${"$x"}', '${"${x}":-b}', '${"${x[1]}"%.*}', "${${x}%.*}"]])])
        self.reads([("a \"${\"${x}\"}\" ${x:-\"\"} \"${x:-\"\"}\" ${x#\"[\"}", [["a", '${"${x}"}', '${x:-""}', '${x:-""}', '${x#"["}']])])

    def test_what_a_name_runs(self):   # an assignment that makes a function or an alias, or names another program
        self.leaves([(c, "a table of what names run") for c in (
            "functions[ls]='sudo reboot'; ls", "x=1 functions[ls]+=y; ls", "dis_functions[ls]=y", "commands[ls]=/sbin/reboot; ls", "BASH_CMDS[$n]=/sbin/reboot; ls",
            "BASH_ALIASES[ls]=y", "aliases[ls]=y", "galiases[ls]=y", "saliases[txt]=y", "a ${functions[ls]::=y}; ls", 'a "${functions[ls]:=y}"', "${functions[ls]=y}",
            "a | time functions[ls]=y b", "a ${#functions[ls]::=y}; ls", 'a "${#functions[ls]:=y}"; ls', "q=${#functions[ls]=y}; ls", "a ${functions[${l[@]}]::=y}; ls",
            "a ${BASH_CMDS[${l[0]}]:=/sbin/reboot}; ls", "options[braceccl]=on; s{u}do r", "a ${options[braceccl]::=on}; s{u}do r", "x=1 options[rcquotes]=on")])
        self.reads([("options=x a ${options} --b=c", [["a", "${options}", "--b=c"]]), ("my_options[1]=2 x", [["x"]]), ("my_functions[1]=2 x", [["x"]]),
                    ("commands='a b' x $commands[git] ${my_funcs[1]:=2} commands[1]=2", [["x", "$commands[git]", "${my_funcs[1]:=2}", "commands[1]=2"]])])

    def test_a_read_of_such_a_table_is_left_too(self):   # telling one from a write is what never ended; main judges the line
        self.leaves([(c, "a table of what names run") for c in (
            "[[ -n ${commands[git]} ]] && a", "[[ -n $commands[git] ]] && a", "[[ -n ${options[k]:-x} ]]", "[[ -n ${#functions[@]} ]]", "[[ -n ${BASH_CMDS[ls]} ]]",
            "[[ -n options[k] ]]", "[[ $x = functions[a] ]] && b", "[[ functions[a]==1 ]] && b", "[[ $x == *$'\\t'* && -n ${commands[git]} ]] && b",
            'a "${options[@]}"', "a ${options[k]:-z}", "a ${#functions[@]}", "a ${commands[${n[1]}]:-y}", "a ${BASH_CMDS[@]}", "a ${BASH_CMDS}", "m[$BASH_CMDS]=1 a", "a ${my_functions[1]:-2}",
            'a "${x:+--options=[$y]}"', 'a "${z:-see options, default=[$y]}"')])   # and where a `[` stands behind the name

    def test_a_table_the_last_reviews_found(self):
        self.leaves([(c, "a table of what names run") for c in (
            "[[ $!BASH_CMDS[zq]'|=5' -eq 5 ]]; zq", "[[ BASH_CMDS[zq]$!=5 -eq 5 ]]; zq", "[[ $!BASH_CMDS[zq]++ -eq 5 ]]; zq", "OPTIND=$!BASH_CMDS++; 0",
            "OPTIND=$!BASH_CMDS[zq]'|=5'; zq",   # bash's `$!` is empty before a job
            "n=1; [[ ${n/#/+&+BASH_CMDS[zq]+} -eq 5 ]]; zq", "n=1; [[ ${n:s/1/functions[zq]+/}+ -eq 5 ]]; zq", "n=1; SECONDS=$n:W,_,s/1/fxnctions/:W,_,s/x/u/[zq]=5; zq",
            "n=11; [[ ${n//1/+}BASH_CMDS[zq] -eq 5 ]]; zq", "n=11; [[ ${n//1/+}functions[zq] -eq 5 ]]; zq", "n=11; [[ ${n:s/1/+/:&}functions[zq] -eq 5 ]]; zq",
            "[[ ${n:s/1/fxnctions/:s/x/u/}'[zq]'${n:s/1/+/}+ -eq 5 ]]; zq",
            "[[ functions${commands[qq]}${u}[zq]=5 -eq 5 ]]; zq", "SECONDS=functions${commands[qq]}${u}[zq]=5; zq", "[[ functions${functions[qq]}${u}[zq]=5 -eq 5 ]]; zq",
            "[[ ${${commands[qq]:-fxnctions}/x/u}'[zq]=5' -eq 5 ]]; zq", "SECONDS=${${commands[qq]:-fxnctions}/x/u}'[zq]=5'; zq",
            "[[ functions[(ws: :)zq]=5 -eq 5 ]]; zq", "[[ functions[(b: 1 :e)zq]=5 -eq 5 ]]; zq", "shopt -s extglob\n[[ BASH_CMDS[+( 5)]=5 -eq 5 ]]; '+( 5)'",
            "m[BASH_CMDS=5]=1; 0", "m[BASH_CMDS+=5]=1; 0", "m[BASH_CMDS++]=1; 0", "m[$1BASH_CMDS=5]+=1; 0",   # an assignment's own subscript
            "n=11; [[ ${n//1/ions[zq]=5,funct} -eq 5 ]]; zq", "n=11; [[ co${n//1/m}ands[zq]=5 -eq 5 ]]; zq",   # typed letters, written twice
            "[[ ${m[1]//1/ions[zq]=5,funct} -eq 5 ]]; zq", "[[ $n:gs/1/ions[zq]=5,funct/ -eq 5 ]]; zq",
            "[[ $n:F,1,gs/1/ions[zq]=5,funct/ -eq 5 ]]; zq", "SECONDS=${n:F,1,gs/1/ions[zq]=5,funct/}; zq",   # no colon before this `s`
            "[[ ${${:-FUNCTION\u017f}:l}'[zq]=5' -eq 5 ]]; zq")])
        self.reads([("[[ $# -gt 1 && $! != 5 ]]", [["[[", "$#", "-gt", "1", "$!", "!=", "5", "]]"]]), ('kill "$!" && wait $!', [["kill", "$!"], ["wait", "$!"]]),
                    ('a "${p[$!]:-x=y}" "${IMG[0]:-my-app:latest}" ${${x%-*}[1]} "${URLS[0]:-https://a.b/files}"',
                     [["a", "${p[$!]:-x=y}", "${IMG[0]:-my-app:latest}", "${${x%-*}[1]}", "${URLS[0]:-https://a.b/files}"]]),
                    ("a ${m[1]//-/_} ${n//1/x}", [["a", "${m[1]//-/_}", "${n//1/x}"]])])

    def test_a_table_whose_name_an_expansion_touches(self):   # beside a `$` its letters in their order are enough
        self.leaves([(c, "a table of what names run") for c in (
            "[[ $u:lfunctions[zq]=5 -eq 5 ]]; zq", "[[ \"$u:rfunctions[zq]=5\" -eq 5 ]]; zq", "SECONDS=$u:tfunctions[zq]=5; zq", "[[ $u[1]:lfunctions[zq]=5 -eq 5 ]]; zq",
            "[[ funct$u:lions[zq]=5 -eq 5 ]]; zq", "[[ $u:q:lfunctions[zq]=5 -eq 5 ]]; zq", "[[ $*:lfunctions[zq]=5 -eq 5 ]]; zq", "[[ $u:h2functions[zq]=5 -eq 5 ]]; zq",
            "[[ $~1functions[zq]=5 -eq 5 ]]; zq", "[[ $=1functions[zq]=5 -eq 5 ]]; zq", "SECONDS=$==1functions[zq]=5; zq", "[[ func$~1tions[zq]=5 -eq 5 ]]; zq",
            "a ${n:0:$=1functions[zq]=5}; zq", "n=11; zq=1; [[ 5*(1,$n:gs/1/ions[zq]=5,0 ,funct/) -eq 5 ]]; zq")])   # a blank in `( … )` ends no word
        self.reads([("[[ ( -n $a && -n $b ) || $s =~ ^(a b|c) ]] && d", [["[[", "-n", "$a", "-n", "$b", "$s", "=~", "^", "a", "b", "c", "]]"], ["d"]]),
                    ('a "${1:-the options}" "${x:-commands}" "${f:-functions}"', [["a", "${1:-the options}", "${x:-commands}", "${f:-functions}"]])])

    def test_letters_an_expansion_writes_of_its_own(self):   # bash: a prefix gives whole names, `@a` an `A`
        self.leaves([(c, "a table of what names run") for c in (
            "[[ ${!BASH_CM@}'[zq]=5' -eq 5 ]]; zq", "[[ ${!BASH_CM*}[zq]=5 -eq 5 ]]; zq", "OPTIND=${!BASH_CM@}[zq]=5; zq", "n=11; a ${n:${!BASH_CM@}[zq]=5}; zq",
            "m[${!BASH_CM@}=5]=1; 0", "[[ ${!BASH_AL@}[zq]=5 -eq 5 ]]\nzq", "declare -A m; m[k]=v; [[ B${m[k]@a}SH_CMDS[zq]=5 -eq 5 ]]; zq", "[[ B${m@a}SH_CMDS[zq]=5 -eq 5 ]]; zq")])
        self.reads([('a "${!AWS_@}" ${m@a} "${n@Q}"', [["a", "${!AWS_@}", "${m@a}", "${n@Q}"]]), ("[[ ${!m[@]} == x ]] && a", [["[[", "${!m[@]}", "==", "x", "]]"], ["a"]])])

    def test_letters_an_assignment_writes_in_the_other_case(self):   # bash's `-u` attribute
        self.leaves([(c, "a table of what names run") for c in (
            "declare -u x; [[ ${x:=bash_cmds}[zq]=5 -eq 5 ]]; zq", "declare -u x; [[ ${x=bash_cmds}[zq]=5 -eq 5 ]]; zq", "declare -u x; OPTIND=${x:=bash_cmds}[zq]=5; zq",
            "declare -u x; n=11; a ${n:${x:=bash_cmds}[zq]=5}; zq", "declare -u x; m[${x:=bash_cmds}=5]=1; 0", "declare -u x; [[ ${x:=bash_cm}DS[zq]=5 -eq 5 ]]; zq",
            "declare -u x; y=x; [[ ${!y:=bash_cmds}[zq]=5 -eq 5 ]]; zq", "declare -u m; w=0; [[ ${m[${w[0]}]:=bash_cmds}[zq]=5 -eq 5 ]]; zq")])
        self.reads([('a "${SCRATCH_DIR:=/tmp/scratch}"', [["a", "${SCRATCH_DIR:=/tmp/scratch}"]]), ('a "${BASH_LIB:=/usr/share/lib}"', [["a", "${BASH_LIB:=/usr/share/lib}"]]),
                    ('a "${ARCHIVE_DIR:=/srv/backups/this-host}" "${x:=commands}"', [["a", "${ARCHIVE_DIR:=/srv/backups/this-host}", "${x:=commands}"]])])

    def test_what_bash_and_zsh_read_apart(self):
        self.leaves([(c, "a } that opens nowhere") for c in (
            "{ a b } always { sudo reboot; }", "{ a b} always { sudo reboot; }", "{ x=1 } always { sudo reboot; }", "{ a {b,c}} always { d; }",
            "{ a > f} always { b; }", "a }", "a $x}")])
        self.leaves([(c, "a group with no blank") for c in ("{sudo reboot}", "a | {sudo reboot }", ">f {sudo reboot}", "time {x=1 sudo reboot}", '{"sudo" reboot}')])
        self.leaves([(c, "an assignment to zsh alone") for c in ("1=2 sudo reboot", "1+=2 sudo reboot", "x=1 10=3 sudo reboot", "é=1 sudo reboot",
                                                                 "ñ+=1 sudo reboot", "é[1]=2 sudo reboot")])
        self.leaves([("cat $${x # }; sudo reboot", "a $$ before a {"), ("é[ # ]=1 x; sudo reboot", "a subscript")])
        self.reads([("a é=1 $$ $$x", [["a", "é=1", "$$", "$$x"]])])
        self.leaves([(c, "zsh's &!") for c in ("sleep 1 &!sudo reboot", "a &! b", "a &| b")])
        self.leaves([(c, "a numeric glob") for c in ("cat f<1-9> b", "cat <-> b", "cat 1<2-3>f")])
        self.leaves([(c, "a group in a ${") for c in ("cat ${u:-=(y)}", "cat ${u:-*(e:y:)}", "cat ${x:-{a} # }; sudo reboot", "cat ${x#{} # }; y")])
        self.leaves([(c, "a substitution") for c in ("cat ${~u:-'*(+y)'}", "cat ${=~u:-'*(+y)'}")])
        self.leaves([(c, "a $ at a brace list's edge") for c in ("cat {$,a}{x:'m[$(y)]'}", "cat {a,$}{x:'m[$(y)]'}")])
        self.reads([("git log @{u} HEAD@{1} {} a{b 'c}' d\\}", [["git", "log", "@{u}", "HEAD@{1}", "{}", "a{b", "c}", "d}"]]),
                    ('a "${x:-=(y)}" "${x:-{b}" "}"; c', [["a", "${x:-=(y)}", "${x:-{b}", "}"], ["c"]]), ("a <1 >f & !b", [["a"], ["!b"]]), ("a & ! b", [["a"], ["b"]])])

    def test_a_brace_list(self):
        self.leaves([(c, "a brace list as the program") for c in ("{sudo,} reboot", "{sudo,reboot}", "su{do,x} y", "x=1 a{1..3}", "a | ${x}{b,c}", "\\${sudo,b} y",
                                                               "su{d'.'.d}o y", "su{d\\..d}o y", "su{d$'.'.d}o y", "su{d.''.d}o y", "su{d.$''.d}o y")])
        self.leaves([(c, "a range that makes a quote") for c in (   # bash's `{A..z}` holds a backslash and a backtick
            "echo {A..z}'$(x y)'", "echo {V..b..6}'$(x y)'", "for q in {A..z}'$(x y)'; do a; done", "echo > {A..z}'$(x y)'", "echo {Z..f..6}x{Z..f..6}")])
        self.reads([("echo {a..z}{A..Z} '{A..z}' \"{A..z}\"", [["echo", "{a..z}{A..Z}", "{A..z}", "{A..z}"]])])
        self.reads([("cp f{,.bak} {a..c}", [["cp", "f{,.bak}", "{a..c}"]]), ("x={a,b} y", [["y"]]), ("${x:-a,b} ./a.b", [["${x:-a,b}", "./a.b"]]), ('"${d:-..}"/x "$d"/../y', [["${d:-..}/x", "$d/../y"]])])

    def test_a_dollar_quote(self):
        self.reads([("echo $'a\\nb\\t\\\\\\'\\\"c'", [["echo", "a\nb\t\\'\"c"]]), ('echo $"a b"', [["echo", "a b"]]),
                    ("echo \"$'x'\"", [["echo", "$'x'"]])])
        for escape in ("\\x41", "\\101", "\\u0041", "\\e", "\\a", "\\cA", "\\\n", "\\\\\\r"):
            with self.subTest(escape):
                self.assertEqual(why(f"echo $'{escape}'"), "an escape in $'…'")

    def test_words(self):
        self.reads([
            ("echo x#y; ls", [["echo", "x#y"], ["ls"]]), ("ls;#c\nls #d\n# e", [["ls"], ["ls"]]), ("echo $# ${#x}", [["echo", "$#", "${#x}"]]),
            ("sudo \\\nreboot", [["sudo", "reboot"]]), ("su\\\n  do\\\n| x", [["su", "do"], ["x"]]), ("a\\ b 'c d'\"e $f\"g", [["a b", "c de $fg"]]),
            ('echo "a\\"b\\c\\$" \'\'', [["echo", 'a"b\\c$', ""]]), ('echo "${x:-"a}b"}"; ls', [["echo", '${x:-"a}b"}'], ["ls"]]),
            ("echo ${x:-'}'} ${y//\\}/_} ${z:-${w}} ${v:-a<b} a$", [["echo", "${x:-'}'}", "${y//\\}/_}", "${z:-${w}}", "${v:-a<b}", "a$"]]),
            ("ls\r\nls", [["ls\r"], ["ls"]]), ('a "b\\\nc"', [["a", "bc"]]), ("$'if' a; c", [["if", "a"], ["c"]]),
            ("a | b\nc d", [["a"], ["b"], ["c", "d"]]), ("", []), ("# only", [])])
        cmd = r.scan("  ec'h'o a").cmds[0]
        self.assertEqual([(w.start, w.end, w.quoted) for w in cmd.words], [(2, 8, True), (9, 10, False)])

    def test_forms_one_shell_reads_its_own_way(self):   # a `time` to bash 3.2, `BASH_CMDS`, zsh's `MEND`, `m[1{]=2` and `:s`
        after = "a group or a test after time's option"
        self.leaves([(c, after) for c in (
            "if time [[ a || x r ]]; then b; fi", "! time [[ a && x ]]", "while ! time [[ a && x ]]; do b; done", "until time [[ a || x ]]; do b; done",
            "if a; then b; elif time [[ a && x ]]; then c; fi", "if time ! [[ a || x ]]; then b; fi", "! time { [[ a || x ]]\n}", "if time (x); then b; fi",
            "if time if [[ a || x ]]\nthen b; fi; then c; fi")])
        self.leaves([(c, "an option of the program time") for c in (
            "if time -o f x r; then b; fi", "! time -p -o f x", "while time '-f' g x; do b; done", "time time -o f x", "time { time -o f x; }")])
        self.reads([
            ("if time a; then b; fi", [["a"], ["b"]]), ("if time -p a; then b; fi", [["a"], ["b"]]), ("time ! [[ a || b ]]", [["[[", "a", "b", "]]"]]),
            ("! x; time [[ a || b ]]", [["x"], ["[[", "a", "b", "]]"]]), ("if a; then time [[ a || b ]]; fi", [["a"], ["[[", "a", "b", "]]"]]),
            ("if a; time [[ b ]]; then c; fi", [["a"], ["[[", "b", "]]"], ["c"]]), ("if { time [[ a ]]; }; then b; fi", [["[[", "a", "]]"], ["b"]])])
        self.leaves([(c, "a table of what names run") for c in (
            "BASH_CMDS=/x; 0", "BASH_CMDS+=/x; 0", "x=1 BASH_ALIASES='y r'", "a ${BASH_CMDS:=/x}; 0", "a ${BASH_CMDS=/x}", "for BASH_CMDS in /x; do 0; done",
            "BASH_CMDS[ls]=/x", "for BASH_ALIASES in x; do a; done")])
        self.reads([("a $BASH_CMDS", [["a", "$BASH_CMDS"]]),
                    ("MY_BASH_CMDS=1 BASH_CMDS2=1 commands=x functions=y a", [["a"]]), ("for commands in a; do b; done", [["b"]])])
        held = "a quoted substitution the shell may run"
        self.leaves([(c, held) for c in (
            "[[ ab =~ b ]]; MEND='path[$(y)]'", "[[ ab =~ b ]]; x=1 MEND+='path[$(y)]' a", "[[ ab =~ b ]]; for MEND in 'path[$(y)]'; do a; done",
            "MBEGIN='path[$(y)]'", "for MBEGIN in 'path[$(y)]'; do a; done")])
        self.reads([("MEND=3 a $MBEGIN", [["a", "$MBEGIN"]]), ("for MEND in {1..3} 7; do a; done", [["a"]]), ("MATCH='$(y)' a", [["a"]])])
        self.leaves([(c, "a subscript") for c in ("m[1{]=2 a", "m[{]=2", "m[1{]+=2 a", "x=1 m[1{]=2 a", "m[${x:-1}{]=2 a", "if m[{1,2}]=2 a; then b; fi")])
        self.reads([("m[${i}]=2 a", [["a"]]), ("m[${x:-1}]={ a", [["a"]]), ("a m[1{]=2", [["a", "m[1{]=2"]])])
        self.leaves([(c, held) for c in (
            "a $PWD:s/r/$'x[$(y)]'/", "a $x:s/1/$x'[$(y)]'/", "a > $x:s/1/$'x[$(y)]'/", "z=$x:s/1/$'x[$(y)]'/", "a $x:s/1/$\"x[\\$(y)]\"/", "a $x:s/1/$'x[`y`]'/",
            "a $x:gs/1/$'x[$(y)]'/", "a $x[1]:s/1/$'x[$(y)]'/", "a $y$x:s_1_$'x[$(y)]'_", "a $x:W:,:s/1/$'x[$(y)]'/", "a $x:l:s/1/$#'x[$(y)]'/",
            "for q in $x:s/1/$'x[$(y)]'/; do a; done", "$x:s/1/$'x[$(y)]'/",
            "a $x:W,_,s/1/$'x[$(y)]'/", "a $x:gW,/,gs/1/$'x[$(y)]'/", "a $x[1]:W,\"_\",s/1/$'x[$(y)]'/",   # no colon before this `s`
            "a \"$m[@]:s/p/\"$'x[$(y)]'/", "a \"b $m[@]:W,_,s/p\"/$'x[$(y)]'/", "a \"${m[@]}$x:s/1/\"$'x[$(y)]'/")])   # and past the quotes
        self.reads([("a \"$h:status (ok)\" \"$x[1]:Warning (b)\"", [["a", "$h:status (ok)", "$x[1]:Warning (b)"]]),
                    ("a \"docker run -v $PWD:/app img:stable sh -c '(cd /app; make)'\"", [["a", "docker run -v $PWD:/app img:stable sh -c '(cd /app; make)'"]])])
        self.reads([("a $x:s/1/b/ $x:h:t $f:src/x", [["a", "$x:s/1/b/", "$x:h:t", "$f:src/x"]]), ("a \"$h:src/$f\" \"$x:see\"", [["a", "$h:src/$f", "$x:see"]]),
                    ("a ${x}:s/1/$'x[$(y)]'/", [["a", "${x}:s/1/x[$(y)]/"]])])

    def test_keywords_and_tests(self):
        self.reads([
            ("if [[ a && b || (c < d) ]]; then x; fi", [["[[", "a", "b", "c", "d", "]]"], ["x"]]),
            ("while ! [[ -n $x ]]; do y; done", [["[[", "-n", "$x", "]]"], ["y"]]), ("[[ a != b ]] && x", [["[[", "a", "!=", "b", "]]"], ["x"]]),
            ("[[ $x =~ ^(a|b)$ ]]", [["[[", "$x", "=~", "^", "a", "b", "$", "]]"]]), ("time [[ a && b ]]", [["[[", "a", "b", "]]"]]),
            ("if a; then b; elif c; then d; else e; fi", [["a"], ["b"], ["c"], ["d"], ["e"]]), ("time -p ! x", [["x"]]), ("time -- x", [["x"]]),
            ("for f in a 'b c'; do x $f; done", [["x", "$f"]]), ("for f\ndo x; done", [["x"]]), ("until a; do b; done", [["a"], ["b"]]),
            ("if (a) then { { b; } }; fi", [["a"], ["b"]]), ("echo if { done", [["echo", "if", "{", "done"]]),
            ("\\if a; 'time' b", [["if", "a"], ["time", "b"]]), ("\\[[ a; b", [["[[", "a"], ["b"]])])
        head = r.scan("for f in a b; do x; done").cmds
        self.assertEqual([(c.kw, [w.value for w in c.assigns]) for c in head], [(["for"], ["f", "in", "a", "b"]), (["do"], []), (["done"], [])])

    def test_a_keyword_right_after_a_test(self):
        self.reads([
            ("if [[ a ]] then sudo reboot; fi", [["[[", "a", "]]"], ["sudo", "reboot"]]), ("{ [[ a ]] }", [["[[", "a", "]]"]]),
            ("while [[ a ]] do b; done", [["[[", "a", "]]"], ["b"]]), ("until [[ ! a ]] do b; done", [["[[", "!", "a", "]]"], ["b"]]),
            ("if a; then [[ b ]] fi", [["a"], ["[[", "b", "]]"]]), ("[[ a ]] > f && b", [["[[", "a", "]]"], ["b"]])])
        self.leaves([(c, "a ]] inside a group") for c in ("[[ a =~ (x ]] # ) ]]; sudo reboot", "[[ a =~ b(x ]] # ) ]] || y")])
        self.leaves([(c, "a substitution") for c in ("! [[ -e =(sudo reboot) ]]", "[[ a&&=(y) ]] | b", "[[ x =~ (b) =(y) ]]")])
        self.leaves([(c, "a ]] with no blank before it") for c in (   # bash's pattern goes on past it
            "[[ a =~ (x)]] || 'm[$(y)]' -eq 1 ]]", "[[ a == @(x)]] || 'm[$(y)]' -eq 1 ]]", "[[ a =~ x|]] || 'm[$(y)]' -eq 1 ]]",
            "[[ a =~ (x)\\\n]] || 'm[$(y)]' -eq 1 ]]", "[[ a =~ (x)]] || zz ]]; y")])
        self.reads([("[[ a =~ ^(x|y)$ ]] && b", [["[[", "a", "=~", "^", "x", "y", "$", "]]"], ["b"]]), ("[[ (a) \\\n]] && b", [["[[", "a", "]]"], ["b"]])])
        self.leaves([(c, "a [[ with no blank") for c in ("[[<-> & sudo reboot ]]", "[[(a) | b ]]", "[[<1-9> a | b ]]", "if [[(a) & b ]]; then c; fi")])
        self.reads([("[[ $l =~ ^([^=]+)=(.*)$ ]] && x", [["[[", "$l", "=~", "^", "[^=]+", "=", ".*", "$", "]]"], ["x"]])])
        self.leaves([(c, "a keyword right after fi or done") for c in (   # zsh takes the word as a program there, from a file or stdin
            "if for q in 1; do a; done then [[ b || x ]]\nfi", "while for q in 1; do a; done do [[ b || x ]]\ndone", "if if a; then b; fi then (|# ); x; (b\n)\nfi",
            "if for q in 1; do a; done ! [[ b || x ]]\nfi", "if for q in 1; do a; done time [[ b || x ]]\nfi", "if for q in 1; do a; done { [[ b || x ]]\n}\nfi",
            "if a; then for q in 1; do b; done else c; fi", "if a; then while b; do c; done elif d; then e; fi", "if a; then if b; then c; fi else d; fi")])
        self.reads([("for q in 1; do if a; then b; fi done", [["a"], ["b"]]), ("if { a; } then b; fi", [["a"], ["b"]]), ("if a; then b; fi\n! c", [["a"], ["b"], ["c"]])])
        self.leaves([("[[ a ]] b", "words after a group or a test"), ("time [[ a ]] -p", "words after a group or a test"),
                     ("if [[ a ]] > f then b; fi", "a keyword after a redirect")])

    def test_a_group_or_a_test_that_is_a_word_to_zsh(self):
        self.leaves([(c, "a group or a test after time's option") for c in (
            "time -p [[ a || x r ]]", "time -- [[ a || x ]]", "time time [[ a || x ]]", "time -p -- [[ a || x ]]", "time -p ! [[ a || x ]]",
            "time ! time [[ a && x ]]", "! time -p [[ a && x ]]", "time -p [[ a || >f ]]", "time -p (|# ); x; (b\n)", "time -p ! (|# ); x; (b\n)",
            "time time (|# ); x; (b\n)", "time -p(|# ); x; (b\n)", "if a; then time -p [[ b || x ]]; fi",
            "time { time [[ a || x ]]; }", "time if a; then time [[ b || x ]]; fi", "time for i in 1; do time [[ b || x ]]; done", "time a | (time ! [[ b || x ]])",
            "time (time (a # ); x; (b\n))", "time { a; { time [[ b || x ]]; }; }",   # inside what another `time` measures
            "time -p { [[ a || x ]]\n}", "time -- if [[ a || x ]]\nthen b; fi", "time time while [[ a || x ]]\ndo b; done", "time { time { [[ a || x ]]\n}\n}", "time -p { a; }",
            "a | time b | { time [[ c || x ]]; }", "a |& >f time ! b |\n(time (a # ); x; (b\n))", "if x=1 time a | { time [[ b || x ]]; }\nthen c; fi",
            "time a | ; { time [[ b || x ]]; }", "a | time b |\n; if time [[ c || x ]]; then d; fi")])   # to zsh a pipe goes on over a `;`
        self.leaves([(c, "an array, a function or a glob group") for c in (
            "shopt -s extglob\n!(a # ); x; (b\n)", "a >'!'; !(|# ); x; (b\n)", ": > '!'; !(+x)", ": > then; then(+x)", "if(a) then b; fi", "time(a)")])
        self.reads([("if (a) then b; fi", [["a"], ["b"]]), ("! (a) && b", [["a"], ["b"]]), ("{(a); }", [["a"]]), ("time (a)", [["a"]]),
                    ("time ! (a)", [["a"]]), ("time ! { a; }", [["a"]]), ("time ! [[ a || b ]]", [["[[", "a", "b", "]]"]])])
        self.reads([("time { a; }; { time [[ b || c ]]; }", [["a"], ["[[", "b", "c", "]]"]]), ("time a || { time [[ b || c ]]; }", [["a"], ["[[", "b", "c", "]]"]]),
                    ("time { time b; }", [["b"]]), ("time { a | b; }; time (c)", [["a"], ["b"], ["c"]]), ("time { [[ a || b ]]; }", [["[[", "a", "b", "]]"]])])
        self.reads([("a | time b; { time [[ c || d ]]; }", [["a"], ["time", "b"], ["[[", "c", "d", "]]"]]), ("a | time b | { time c; }", [["a"], ["time", "b"], ["c"]]),
                    ("a | { time b; } | { time [[ c || d ]]; }", [["a"], ["b"], ["[[", "c", "d", "]]"]])])

    def test_time_is_a_program_after_a_pipe(self):
        self.reads([
            ("a | time -f f sudo x", [["a"], ["time", "-f", "f", "sudo", "x"]]), ("a |& time b", [["a"], ["time", "b"]]),
            ("a |\ntime b", [["a"], ["time", "b"]]), ("a | { time b; }", [["a"], ["b"]]), ("a | (time b)", [["a"], ["b"]]),
            ("time -p -- b", [["b"]]), ("time b -o f", [["b", "-o", "f"]])])
        self.leaves([(c, "an option of the program time") for c in (   # bash's posix mode and dash run x
            "time -o f x r", "time -p -o f x", "time -p -p b", "time -- -p b", "time '-p' x", "POSIXLY_CORRECT=1\ntime -o f x r",
            "a ${POSIXLY_CORRECT:=1}\ntime -o f x", "for POSIXLY_CORRECT in 1; do a; done\ntime -o f x", "set -o posix\ntime -f f x")])
        self.assertEqual(r.scan("time -p b").cmds[0].kw, ["time", "-p"])

    def test_a_subscript_where_a_command_may_start(self):
        for command in ("m[ # ]=1; sudo reboot", "m[a #b]; sudo reboot", "m[i + 1]=v sudo reboot", "m[1 & 2]=x sudo reboot", "m[${#n[@]}]=v x",
                        "m[n[0]]=v sudo reboot", "m[']']=1 sudo reboot", 'm["x]y"]=1 x', "x=1 m[ 1 ]=2 y", "if m[ 1 ]=2 y; then z; fi", "m[1"):
            with self.subTest(command):
                self.assertEqual(why(command), "a subscript")
        self.reads([("m[1]=x sudo reboot", [["sudo", "reboot"]]), ("m[${b}]+=x y", [["y"]]), ("echo m[ # ]", [["echo", "m["]]), ("[ a ]", [["[", "a", "]"]])])

    def test_a_test_that_ends_where_a_condition_is_due(self):   # zsh takes that `]]` as a word and reads on
        self.leaves([(c, "a ]] where a condition is due") for c in (
            "[[ ]] && 'path[$(y)]' -eq 1 && -n a ]]", "[[ ! ]] || 'path[$(y)]' -eq 1 || -n a ]]", "[[ a && ]] && 'path[$(y)]' -eq 1 && -n a ]]",
            "[[ '' || ]] && 'path[$(y)]' -eq 1 && -n a ]]", "[[ ]] && -n a ]] && b", "[[ ! ! ]] && -n a ]] && b")])
        self.reads([("[[ $x == ! ]] && b", [["[[", "$x", "==", "!", "]]"], ["b"]]), ("[[ '!' ]]", [["[[", "!", "]]"]]),
                    ("[[ a && ! b ]]", [["[[", "a", "!", "b", "]]"]]), ("[[ $x =~ ^(a|)$ ]]", [["[[", "$x", "=~", "^", "a", "$", "]]"]])])

    def test_a_continued_line_joins_what_it_splits(self):
        self.leaves([(c, "a continued line inside a word") for c in (
            "x\\\n=1 sudo reboot", "2\\\n>f sudo reboot", "sudo 2\\\n>f reboot", "m\\\n[ # ]=1; x", "su\\\ndo x", "echo a\\\n#b", "echo ${\\\n x; }")])
        self.leaves([(c, "a continued line inside an operator") for c in (
            "sudo &\\\n>f reboot", "a |\\\n| b", "a |\\\n& b", "(\\\n(x++))", "a >\\\n>f", "[[ -e <\\\n(sudo reboot) ]]")])
        self.reads([("a &&\\\nb |\\\n c \\\n| d", [["a"], ["b"], ["c"], ["d"]]), ("a \\\n2>f b", [["a", "b"]])])

    def test_assignments(self):
        cmd = r.scan('A=1 b[$i]+="x y" sudo C=2').cmds[0]
        self.assertEqual(([w.value for w in cmd.assigns], [w.value for w in cmd.words]), (["A=1", "b[$i]+=x y"], ["sudo", "C=2"]))
        self.reads([('"A"=1 x', [["A=1", "x"]]), ("1a=2 x", [["1a=2", "x"]])])

    def test_a_number_of_the_shells_own(self):   # its value is evaluated
        self.leaves([(c, "a quoted substitution the shell may run") for c in ("OPTIND='m[$(x)]'", "a; RANDOM='path[$(x)]' b", "SECONDS+='m[`x`]'",
            "LINENO+='m[$(x)]'", "status+='m[$(x)]'", "SRANDOM='m[$(x)]'", "for OPTIND in 1 'm[$(x)]'; do a; done", "for RANDOM in 'm[`x`]'; do a; done",
            "for OPTIND in {'m[','m[$'}{'1]','(x)]'}; do a; done",
            "REPORTTIME='m[$(x)]'", "REPORTMEMORY='m[$(x)]'", "for SECONDS in 'path['{'$'..'%'}'(x)]'; do a; done", "for SECONDS in 'aliases['{'#'..'%'}'(x)]'; do a; done",
            "for SECONDS in 'path['{'$'.$'.''%'}'(x)]'; do a; done", "for SECONDS in 'path['{'$'.${u:-.}'%'}'(x)]'; do a; done",
            "for SECONDS in 'path['{\\$..3}'(x)]'; do a; done", "for SECONDS in 'path['${1}{'$'..'%'}'(x)]'; do a; done")])
        self.reads([("for OPTIND in {1..3} {80,120} ${n} ${w[@]} 2; do a; done", [["a"]])])
        self.reads([("OPTIND=1 a; S='$(x)' b", [["a"], ["b"]]), ("for OPTIND in 1 $n; do a; done; for x in '$(y)'; do b; done", [["a"], ["b"]])])

    def test_redirects_stay_on_their_command(self):
        for command, want in (
                ("echo a 2>&1 >>f", [(">&", "2", "1"), (">>", "", "f")]), ("a &>f", [("&>", "", "f")]), ("a &>> f", [("&>>", "", "f")]),
                ("a >|f", [(">|", "", "f")]), ("a <> f 3<&-", [("<>", "", "f"), ("<&", "3", "-")]), ("a <<< 'b c'", [("<<<", "", "b c")]),
                ("a > \\\n f", [(">", "", "f")]), ("a >'x y'$z", [(">", "", "x y$z")]), ("(a) > f", [(">", "", "f")]),
                ("while a; do b; done < f", [("<", "", "f")]), ("{ a; } 2> f", [(">", "2", "f")]),
                ("test -f a&&>/srv/x.plist", [(">", "", "/srv/x.plist")]), ("> f", [(">", "", "f")])):
            with self.subTest(command):
                last = r.scan(command).cmds[-1]
                self.assertEqual([(op, fd, w.value) for op, fd, w in last.redirs], want)
        self.leaves([(c, "a digit before &>") for c in ("2&>f sudo reboot", "echo 2&>>f", "a && 12&>f b c")])
        self.reads([("echo a2&>f 'b'1", [["echo", "a2", "b1"]]), ("echo a2>f b", [["echo", "a2", "b"]]), ("sudo >&- reboot", [["sudo", "reboot"]])])
        self.leaves([(c, "a word after a closed descriptor") for c in (">&-sudo reboot", "sudo <&-reboot now")])
        self.leaves([(c, "a descriptor that is moved") for c in ("a >&2-", "a 3>&1-", "a <&0- b", "a >&2\\-", "{ a; } >& 2-")])
        self.reads([("a >&2-x 3>&- >&$n- <&-", [["a"]])])
        self.leaves([(c, "a redirect to !") for c in ("echo x >! f", "echo x >>! f", "echo x &>! f", "echo x >!f")])

    def test_pipes_and_groups(self):
        def places(command):
            cmds = r.scan(command).cmds
            first = {c.pipe: k for k, c in reversed(list(enumerate(cmds)))}   # a pipe by the first command that stands in it
            return [("".join(c.kw) + " ".join(w.value for w in c.words), first[c.pipe], c.stage, c.amp) for c in cmds]
        self.assertEqual(places("a |& b |\n# c\n d & e"), [("a", 0, 0, False), ("b", 0, 1, True), ("d", 0, 2, False), ("e", 3, 0, False)])
        self.assertEqual(places("a | ; b; c"), [("a", 0, 0, False), ("b", 0, 1, False), ("c", 2, 0, False)])   # zsh; a syntax error to bash
        self.assertEqual(places("a |& (b; c | d) | e"), [("a", 0, 0, False), ("(", 0, 1, True), ("b", 2, 0, False), ("c", 3, 0, False),
                                                       ("d", 3, 1, False), (")", 0, 1, True), ("e", 0, 2, False)])
        for one, start, end in (("{ b; }", "{", "}"), ("while b; do c; done", "while", "done"), ("if b; then c | d; fi", "if", "fi"),
                                ("for x in b; do c; done", "for", "done")):
            with self.subTest(one):
                got = places(f"a |& {one} | e")
                self.assertEqual([got[1], *got[-2:]], [(start, 0, 1, True), (end, 0, 1, True), ("e", 0, 2, False)])
                self.assertTrue(all(pipe and not amp for _, pipe, _, amp in got[2:-2]))   # what it holds: pipes of its own

    def test_rarer_forms_one_shell_runs_unseen(self):
        self.leaves([(c, "a quoted substitution the shell may run") for c in (
            r"SECONDS='path['$n:W,/,s/1/\$/'(x)]' a", r"SECONDS='path['$n:F,1,s/1/\$/'(x)]' a", r"SECONDS='path['${n:gW,/,s/1/\$/}'(x)]' a",
            r"[[ 'path['\$${u:-'(x)'}']' -eq 1 ]] && a", r'make >& "\$${u:-(x)}"', r"make >& '$'${n/#/'(x)'}", r"make >& '<'${n:+'(x)'}",
            r'make >& ${x:-"<$y(z)"}', r"[[ 'm['${n/#/'$'&'(x)'}']' -eq 1 ]] && a", r"make >& ${n/#/'$'&'(x)'}",
            r"SECONDS='path['${${u:-'1(x)'}:s/1/\$/}']'", r"SECONDS='path['${${:-'1(x)'}/1/\$}']'", r'[[ ${"${u:-path[1(x)]}"/1/\$} -eq 1 ]] && a')])
        self.leaves([(f"cat \"{c}[}}\"'$(x)'\"]}}\"", "a subscript") for c in (
            "${x[1]", "${@", "${*", "${?", "${-", "${!", "${#", "${#@", "${${x}", '${"${x}"', "${#${x}", "${${x}[1]", "${${x[1]}", '${"$x"', "${x@Q", "${x[0]@Q",
            "${!x${*}", "${x@Q${n}", "${!x[1]${*}", "${!x[1]!${*}", "${x!${*}", "${x[1]a${*}", "${!m@U]",
            "${!x]${*}", "${!x*${*}", "${!x[1]*${*}", "${x@Q{", "${x[1]@Q{", '${x@"}"', "${@@Q{", "${x@{", "${x@\\}")])
        same = ["${!x*}", "${!x[*]}", "${*}", "${#*}", "${*:2}", "${*// /,}", "${x%%*}", "${x[0]%%*}", "${!x@}", "${!@}", "${x@Q}", "${x[@]@Q}", "${@@Q}"]
        self.reads([("a " + " ".join(f'"{w}"' for w in same), [["a", *same]])])
        self.leaves([(c, "a $$ before a quote") for c in (
            r"echo $$'a\' # '; sudo reboot", r"x a$$'a\''$(y)''a\' z", "echo $$$$'a'", "a ${x:-$$'a'}")])
        self.leaves([(c, "a keyword after an assignment") for c in (
            "if x=1 if sudo reboot; then a; fi", "while x=1 while y; do z; done", "until x=1 until y; do z; done", "if x=1 then y; fi",
            "if a; then x=1 else y; fi", "if m[1]=1 >f if y; then z; fi", "x=1 if a")])
        self.leaves([(c, "a keyword after an assignment") for c in (
            "if x=1 time if y; then z; fi", "if x=1 ! if y; then z; fi", "if x=1 time ! if y; then z; fi", "if x=1 time >f if y; then z; fi",
            "if x=1 repeat 1 if y; then z; fi", "if x=1 coproc if y; then z; fi", "x=1 nocorrect SECONDS='m[$(y)]'")])
        self.leaves([(c, "a keyword after a piped time") for c in (
            "a | time ! [[ 'm[$(y)]' -eq 1 ]]", "a | time >f [[ 'm[$(y)]' -eq 1 ]]", "a |& time nocorrect SECONDS='m[$(y)]'", "if a | time if x; then b; fi",
            "a | time foreach SECONDS in 'm[$(y)]'; b; end")])
        self.leaves([("a | time =x b", "a program after a ="), ("a | time ! $u=x b", "a program after a ="), ("a | time {x,b} c", "a brace list as the program"),
                     ("a | time {x b}", "a group with no blank"), ("a | time 1=2 x", "an assignment to zsh alone")])
        self.leaves([(c, "a quoted substitution the shell may run") for c in ("a | time SECONDS='m[$(y)]' b", "a | time ! n=1 SECONDS='m[$(y)]'")])
        self.leaves([("a | time m[1 & 2]=1 x", "a subscript"), ("repeat 1 SECONDS='m[$(y)]'", "repeat"), ("nocorrect SECONDS='m[$(y)]'", "nocorrect"),
                     ("foreach SECONDS in 'm[$(y)]'; :; end", "foreach")])
        self.reads([("a | time ! n=1 b if", [["a"], ["time", "!", "n=1", "b", "if"]]), ("LC_ALL=C time make -j4 if", [["time", "make", "-j4", "if"]]),
                    ("a | time -p [[ b", [["a"], ["time", "-p", "[[", "b"]]), ("a repeat 2 foreach nocorrect", [["a", "repeat", "2", "foreach", "nocorrect"]])])
        self.leaves([(c, "a subscript") for c in ("m[${x:-]}]=1 sudo reboot", "m[${x%]*}]+=1 y", "m[$x${y:-]}]=1 z",
            "m[${x:-${u}]}]=1 sudo reboot", "m[a${x%${u}]}]+=1 y", "if m[${x:-${u}]}]=1 y; then a; fi", 'a ${"$x a"}')])
        self.reads([("m[${i}]=1 a", [["a"]]), ("m[${x:-0}]=1 a", [["a"]])])
        self.leaves([(c, "a value zsh runs") for c in ("STTY='sane; sudo reboot' a", "x=1 STTY+='; y' a", "a | time STTY='; y' b")])
        self.reads([("a STTY=x", [["a", "STTY=x"]]), ("MY_STTY=x b", [["b"]])])
        self.leaves([(c, "a NUL") for c in ("a\nz\0x b", 'a "$\0(y)"')])
        self.leaves([(c, "a redirect that names its descriptor") for c in (
            "cat {m[']$(x)']}>f", "exec {m[[]'$(x)']}>f", r"a {m['$(x)'a\]*]}<f", "a {m[\"$x]\"'$(x)']}<<<f")])
        self.leaves([(c, "a redirect that names its descriptor") for c in (   # zsh takes it over a blank too
            "a {fd} >f b", "a {fd}&>f b", "a {fd} &>>f b", "a {1} >f b", "a {fd} <<<q b", "a {fd} \\\n>&2 b", "a | b {fd}\t</dev/null c")])
        self.reads([("find . -exec a {} >f", [["find", ".", "-exec", "a", "{}"]]), ("a {fd} 2>f '{fd}' >f {b,c} >f", [["a", "{fd}", "{fd}", "{b,c}"]]),
                    ("a {fd}; >f b", [["a", "{fd}"], ["b"]])])
        self.leaves([(c, "a name bash takes the quotes off twice") for c in (
            "a >& \"'/srv/live.plist'\"", r"a >& 'b\c'", "a 1>& '\"b\"'", r"a >& \'b\'")])
        self.reads([
            ("[[ $a && ($b || $c) ]] && d", [["[[", "$a", "$b", "$c", "]]"], ["d"]]),
            ('a "${x:-${y:-(none)}}" "${x:-/tmp/a$$}"', [["a", "${x:-${y:-(none)}}", "${x:-/tmp/a$$}"]]),
            ('a "${@[1]}" "${${x}[1]}" "${x#[}" "${x:-${y}[}" "${x[1]/[ab]/}"', [["a", "${@[1]}", "${${x}[1]}", "${x#[}", "${x:-${y}[}", "${x[1]/[ab]/}"]]),
            ("a $$$'b' \"$$'c'\" $?'d' $$ 'e'", [["a", "$$b", "$$'c'", "$?d", "$$", "e"]]),
            ("a \"$d {'k':False}; f(1)\"", [["a", "$d {'k':False}; f(1)"]]),
            ("x=1 'if' a", [["if", "a"]]), ("LC_ALL=C time a", [["time", "a"]]), ("x=1 echo if", [["echo", "if"]]),
            ("m[${b:-1}]=x m[$b]=2 y", [["y"]]), ("a >& 'b c' >& \"$d/e.log\" > \"'f'\" 2>&1", [["a"]])])

    def test_a_word_that_only_looks_like_the_grammars_own(self):
        self.reads([("[[ a = ']]' || x ]]", [["[[", "a", "=", "]]", "x", "]]"]]), ("for if in a; do b; done", [["b"]]), ("<<< x | b", [["b"]])])
        self.leaves([(">f (x)", "an array, a function or a glob group"), ("time ! { time [[ a || x ]]; }", "a group or a test after time's option")])

    def test_what_the_second_reading_joins_or_sets(self):
        self.leaves([(c, "a quoted substitution the shell may run") for c in (   # bash 5.3
            "[[ 'm[${'$u' x; }]' -eq 1 ]]", "[[ 'm[${'$u'| x; }]' -eq 1 ]]", "[[ 'm[$'$u'{ x; }]' -eq 1 ]]", "[[ -v 'm['\\$$u'{ x; }]' ]]",
            "OPTIND='m[${'${u:-' x; }'}']'", "OPTIND='m['${n/1/\\$}$u'{ x; }]'", '[[ "m[$"$u"{ x; }]" -eq 1 ]]', 'OPTIND="m[${u:-$}$u{ x; }]"')])
        self.leaves([(c, "a table of what names run") for c in (
            "[[ 'path[${functions[zq]::=x}]' -eq 1 ]]; zq", "SECONDS='path[${functions[zq]::=x}]'; zq", "[[ 'path[${aliases[zq]::=x}]' -eq 1 ]]\nzq",
            "[[ 'path[${options[braceccl]::=on}]' -eq 1 ]]; z{q}w a", "a $v:F:functions[zq]=5:h; zq", 'a "$v:F:functions[zq]=5:h"; zq',
            "[[ functions[zq]=5 -eq 5 ]]; zq", "[[ 'functions[zq]|=5' -eq 5 ]]; zq", "[[ 'functions[zq]++' -eq 5 ]]; zq", "SECONDS=++functions[zq]; zq",
            "[[ BASH_CMDS[zq]=5 -eq 5 ]]; zq", "[[ 'BASH_CMDS[zq] = 5' -eq 5 ]]; zq", "[[ BASH_CMDS=5 -eq 5 ]]; 0", "OPTIND='BASH_CMDS[zq]=5'; zq",
            "[[ 'm[${BASH_CMDS[zq]:=5}]' -eq 1 ]]; zq", 'SECONDS="$u"functions[zq]=5; zq', "[[ 'funct'$u'ions[zq]=5' -eq 5 ]]; zq")])
        self.leaves([(c, "a substitution") for c in ('a "${{v} sudo reboot}"', "a \"${.a.b[}\"'$(x)'\"]}\"")])   # zsh past 5.9.3
        self.reads([('[[ "${opts[k]}" = "a=b" && $z == \'$HOME\' && ${y} == c ]] && b "${v//\\$/_}" "${{ m.id }}"',
                     [["[[", "${opts[k]}", "=", "a=b", "$z", "==", "$HOME", "${y}", "==", "c", "]]"], ["b", "${v//\\$/_}", "${{ m.id }}"]])])

    def test_what_the_second_reading_makes_of_pieces(self):
        self.leaves([(c, "a quoted substitution the shell may run") for c in (   # bash 5.3: a blank of `$'…'`, and a `$` that stands alone
            r"[[ $'m[${\tx;}]' -eq 1 ]]", r"[[ $'m[${\nx;}]' -eq 1 ]]", r"[[ 'm[${'$'\t''x;}]' -eq 1 ]]", r"OPTIND=$'m[${\tx;}]'", r"[[ -v $'m[${\tx;}]' ]]",
            r"OPTIND=m[$\{$u\ x\;\ \}]", 'n=1; OPTIND="m[${n/#/$&$u{ x; };}]"')])
        self.leaves([(c, "a table of what names run") for c in (
            "[[ 'functions[zq]=~5' -eq 5 ]]; zq", "[[ BASH_CMDS[zq]=~5 -eq 5 ]]; zq", "[[ 'BASH_CMDS[zq] =~ 5' -eq 5 ]]; zq", "[[ functions[(e)zq]=~5 -eq 5 ]]; zq",
            "for SECONDS in 'functions[zq]=~5'; do a; done; zq", "a $v:F:functions[zq]=~5:h; zq",   # `=~` in arithmetic
            "[[ 'path[${functions[zq]==5}]' -eq 1 ]]; zq", "SECONDS='path[${functions[zq]:==5}]'; zq", "[[ 'path[${functions[zq]'$u'==5}]' -eq 1 ]]; zq",   # it sets `=5`
            "[[ 'funct'${u#x}'ions[zq]=5' -eq 5 ]]; zq", '[[ "${u#x}"functions[zq]=5 -eq 5 ]]; zq', "[[ 'funct'${u:+x}'ions[zq]=5' -eq 5 ]]; zq",
            "[[ 'BASH_CM'${u[1]}'DS[zq]=5' -eq 5 ]]; zq", 'OPTIND="${u%x}"BASH_CMDS[zq]=5; zq', "[[ 'BASH_'${u:+${w}x}'CMDS[zq]=5' -eq 5 ]]; zq",
            "[[ ${u:-funct}${w#x}ions[zq]=5 -eq 5 ]]; zq", "[[ 'funct'$u[1]'ions[zq]=5' -eq 5 ]]; zq", "[[ $1functions[zq]=5 -eq 5 ]]; zq", "[[ 'BASH'$u'_CMDS=5' -eq 5 ]]; 0",
            "[[ BASH''_CMDS=5 -eq 5 ]]; 0", "[[ 'BASH_CMDS[zq]+'${u#x}'+' -eq 5 ]]; zq", "OPTIND='path[${BASH_CMDS[zq]'$u':=5}]'; zq", "OPTIND='path[${BASH_CMDS[zq'${u:-]}':=5}]'; zq",   # a name or an operator in pieces
            "[[ ${${:-'FUNCTIONS[zq]=5'}:l} -eq 5 ]]; zq",
            "[[ $'functions[zq]|=5' -eq 5 ]]; zq", "SECONDS=$'functions[zq]|=5'; zq", "[[ $'functions[zq]++' -eq 5 ]]; zq", "[[ $'BASH_CMDS[zq] = 5' -eq 5 ]]; zq",
            '[[ $"BASH_CMDS[zq]|=5" -eq 5 ]]; zq', r"[[ $'\tfunctions[zq]=5' -eq 5 ]]; zq")])   # the last six: behind the `$` of a `$'…'`
        self.reads([("[[ $x =~ ^options$ && $y = a[b] ]] && c", [["[[", "$x", "=~", "^options$", "$y", "=", "a[b]", "]]"], ["c"]]),
                    ("m[$i+1]=2 a", [["a"]]), ("[[ $x == *$'\\t'* && -n ${cmds[git]} ]] && b", [["[[", "$x", "==", "*\t*", "-n", "${cmds[git]}", "]]"], ["b"]])])

    def test_caps(self):
        n, k = r.MAX_DEPTH, r.MAX_CMDS
        for opened, closed in (("( ", " )"), ("{ ", "; }"), ("if a; then ", "; fi"), ("while a; do ", "; done"), ("${x:-", "}"), ('"${x:-', '}"')):
            with self.subTest(opened):
                self.assertIsNone(why(opened * n + "a" + closed * n))
                self.assertEqual(why(opened * (n + 1) + "a" + closed * (n + 1)), "nested too deep")
        for one, close in (("$(", ")"), ("<(", ")"), ('"$(', ')"'), ("${x:-$(", ")}")):   # with the `${…}` around them
            deep = n // (2 if "{" in one else 1)
            with self.subTest(one):
                self.assertIsNone(why("a " + f"{one}a " * deep + close * deep))
                self.assertEqual(why("a " + f"{one}a " * (deep + 1) + close * (deep + 1)), "nested too deep")
        self.assertIsNone(why("a $( " + "( " * n + "a" + " )" * n + ")"))   # each list has its own groups
        for one, count in (("a; ", 1), ("(a); ", 2), ("{ a; }; ", 2), ("$(a); ", 3), ("a `a`; ", 3), ("a $((1)); ", 2)):   # a group counts beside the command it holds
            with self.subTest(one):
                self.assertIsNone(why(one * (k // count)))
                self.assertEqual(why(one * (k // count + 1)), "too many commands")
        for one, per in (("if a; then b; fi\n", 3), ("if a; then\nb; fi\n", 4), ("! (a)\n", 3)):   # so does a keyword that stands alone
            with self.subTest(one):
                self.assertIsNone(why(one * (k // per)))
                self.assertEqual(why(one * (k // per + 1)), "too many commands")
        self.assertIsNone(why("#" * r.MAX_CHARS))
        self.assertEqual(why("#" * (r.MAX_CHARS + 1)), "too long")


HOSTILE = [   # the design's 30 inputs built to be slow (hostile.py)
    "sed 's/a/b/;" + " " * 2000 + "p' f", "sed 's/a/b/;" + "\n" * 2000 + "p' f", "ls" + " " * 200000 + "; " + D, "ls" + " " * 199000 + "; " + D,
    "ls" + "\n" * 50000 + D, "$(" * 9 + "sudo reboot" + ")" * 9, "$(" * 1500 + D + ")" * 1500, "(" * 3000 + D + ")" * 3000,
    "cat > n.md <<EOF\n" + ("`a` " * 100 + "\n") * 490 + "EOF", "echo `echo " + "\\`ls\\` " * 200 + "`",
    "echo " + "".join("\\" * (2 ** min(k, 6) - 1) + "`" for k in range(12)) + " x", "echo " + "'a' " * 20000 + "; " + D, "echo " + '"' * 9999,
    "echo " + "it's " * 5000, "cat > n <<EOF\n" + "it is $(don't\n" * 3000 + "EOF",
    "cat > n <<'EOF'\n" + "- line of text with a ; and a | and `x`\n" * 100000 + "EOF", "bash <<'EOF'\n" + "echo line\n" * 100000 + "EOF",
    "bash <<'EOF'\n" + "echo line\n" * 5000 + "EOF", "ls; " * 20000 + D, "cat x | " * 5000 + "head", "ssh host " * 400 + D,
    D + " --note '" + "a/b c " * 900 + "'", "cat " + " ".join(f"<<E{k}" for k in range(2000)) + "\n" + "".join(f"x\nE{k}\n" for k in range(2000)),
    "echo " + "${x:-" * 5000, "[[ a " * 3000, "sed 's/" + "[^,]*," * 40 + "x' f", "S='a\n" + 'ssh h "$S"\n' * 10 + "'; ssh h \"$S\"",
    "echo x " + "> /tmp/f " * 10000, "bash <<'EOF'\n" + "( " * 24000 + "x" + " )" * 24000 + "\nEOF", "echo " + "a" * 1_000_000]
AT_THE_CAPS = ["{" * 99000, "echo ${x" + "'a'$y" * 19900 + "}", "echo ${m[" + "$i" * 49000 + "]}", "echo " + "${m[x " * 19000, "a[ " * 30000, "a[1]=2;" * 390 + "a[" + "x" * 97000, "x " + "a[ " * 30000, "1" * 99000, "${x:-" + "a<" * 49000 + "}", "a=1 " * 24000, "\\\n" * 49000 + "x",
               "a " + "{" * 49000 + "}" * 49000, "a $m[" + "${m}" * 24000, "a " + "$" * 99000, "a >& '" + "$," * 49000 + "'", "a >& '" + "<" * 49000 + "('",
               "a " + "$x:" * 32000, 'a "' + "$x\\\n" * 24000 + '"', 'a "$x' + "\\\n" * 49000 + '"', "a >& '" + "{" * 99000 + "'",
               "a | time " + "! " * 24000, "a | time " + "n=1 " * 24000, "$" * 99000, "$" + "#" * 99000, "$u" + '"' * 98000 + "=", "$u" + "\\a" * 49000, "a " + "{fd} " * 19000,
               "a {fd}" + " " * 99000, "a " + '${""' * 24000, "functions[" + "a" * 99000,
               "a $" + "\u00e9" * 97000, 'a "$x' + "\u3055" * 97000 + '"', "\u00e9" * 97000, "a {" + "\u00e9" * 97000 + "-}>f", "a ${x" + "\u00e9" * 97000 + "}",   # letters past ASCII, in each pattern
               "\u00e9" * 97000 + "[1", 'a "$x' + "\u00e9" * 97000 + '\\\n"', "a ${" + "functions[" * 9900 + "}", "$u" + "$=x" * 32000, "a $" + "~" * 98000 + "x", "a $" + "#" * 98000 + "$", "a ${" + '"$' * 49000,
               "a >& '$" + "{" * 99000 + "'", "OPTIND=" + "\\$" * 49000, "for OPTIND in " + "'$' " * 24000 + "; do a; done", "[[ '$functions[" + "[a]" * 30000 + "' ]]",
               "[[ " + "a=$u " * 19000 + "]]", "a " + "${x:-" * 6 + "$'a'" * 24000 + "=[" + "}" * 6, "OPTIND=$u=[" + "'f'u'n'c't'" * 9000,
               "a " + "$(b) " * 130 + "x" * 98000, "a " + "`b` " * 130 + "`" + "x" * 98000, "a $((" + "1" * 98000, "a $((" + "(1" * 49000, "a $((" + "(1)" * 32000, "a $((" + "$a" * 49000 + "))",
               "a " + "${x:-$(b " * 3 + "'$'{" * 24000 + ")}" * 3, "a $(b #" + "x" * 98000, "a " + "<(" * 49000, "a $(" + "a<" * 49000,
               "OPTIND=$u=[" + "options" + "'" * 90000, "a " + "${x:-" * 6 + "$'a'" * 24000 + "snoitcnuf[" + "}" * 6, "a " + "${x:-" * 6 + ":g" * 45000 + "$snoitcnp[1]" + "}" * 6]
AT_THE_CAPS_OFFERS = ["a > " + "\\a" * 45000 + ",{b}", "a > " + "{a}" * 30000 + ",b", "a > " + "{" * 90000,
                      "a " + "> {a,b} " * 200, "a > {1..100000000}"]


class Time(unittest.TestCase):
    def test_no_input_is_slow(self):
        self.assertEqual(len(HOSTILE), 30)
        # linear at the caps too, at most 0.5 s on Python 3.9 (six `${…}`, each judged whole, over a table's letters); a pattern that backtracks takes far longer
        for command, bound in [(c, 0.5) for c in HOSTILE] + [(c, 1) for c in AT_THE_CAPS]:
            with self.subTest(command[:60]):
                start = time.process_time()
                why(command)
                self.assertLess(time.process_time() - start, bound)
        for command in AT_THE_CAPS_OFFERS:
            with self.subTest(command[:60]):
                start = time.process_time()
                try:
                    r.offers(command, "/s")
                except r.Unmodelled:
                    pass
                self.assertLess(time.process_time() - start, 0.5)
        for command in ("echo x " + "> /tmp/f " * 888, "echo x " + " ".join(f"> /tmp/f{k}" for k in range(888))):
            with self.subTest(command[:40]):
                start = time.process_time()
                self.assertEqual(len(redirs(command)), 888)
                self.assertLess(time.process_time() - start, 0.1)


class Offers(unittest.TestCase):
    """What the hook judges beside its own reading: offers() (S2)."""

    def offers(self, table):
        for command, want in table:
            with self.subTest(command):
                self.assertEqual([" ".join(o.words) for o in r.offers(command, "/s")], want)

    def test_a_wrapper_comes_off_with_its_options_values_and_assignments(self):
        self.offers([(f"{w} x a", ["x a"]) for w in (
            "timeout -k 5 60", "timeout --signal=KILL $T", "nice -5", "nice -n5", "env -u Q A=b a.b=1", "env - A={1,2}", "env -a n", "sudo -nu r",
            "sudo --user r A=1", "stdbuf -oL -e 0", "setsid -f", "flock -nw 5 /l", "ionice -tc 3", "chrt -T 5 -d 0", "chrt -o",
            "nohup", "xargs -rn 1", "xargs --max-lines", "xargs -a f -I %", "caffeinate -it 5", "command -p", "exec -la q", "noglob", "-",
            "/usr/bin/env", "'nice' -n 5", "\\time -f %e", "sudo -- timeout 5 nice")]
            + [(f"a | time {w} x", ["a", "x"]) for w in ("-p", "!", "A=1", "-p ! A=1 B=2", "! nice")])
        self.offers([("sudo -i", []), ("command -v x", []), ("command -pV x; y", ["y"]), ("A=1", []), ("timeout 5", []), ("sudo -u", []),
                     ("flock -w 5 /l -c 'x a'", ["-c x a"]), ("env -S 'x a'", []), ("[[ -f x ]] && y", ["y"])])

    def test_no_offer_where_another_word_may_be_the_program(self):
        self.offers([(c, []) for c in ("sudo {x,} y", "sudo =x y", "sudo -u {r,x} y", "$u {x,} y",
                                       "$u =x y", "sudo ${u:-$v} =x y", '"$@" {x,y}', "timeout {5,x} y")])
        self.offers([("$TOP/x {a,b}", ["$TOP/x {a,b}"]), ("$u x", ["$u x"]), ("sudo $u=x y", ["y"]), ("env J='{\"a\":1,\"b\":2}' x", ["x"]),
                     ("a | time -p {y,b}", ["a"])])

    def test_a_substitution_starts_in_its_holders_folder_and_keeps_its_own_cd(self):
        for command, want in (
                ("cd a; x $(cd /b; y; (cd c; z)) $(w) <(cd d; v); u", [("y", "/b"), ("z", "/b/c"), ("w", "/s/a"), ("v", "/s/a/d"), ("x $() $() $()", "/s/a"), ("u", "/s/a")]),
                ("cd $(x); y", [("x", "/s"), ("y", "/s")]), ("cd a; { cd b; } > >(x); (cd c) > >(y); z", [("x", "/s/a"), ("y", "/s/a/b"), ("z", "/s/a/b")]),
                ("a `cd b; x \\`cd c; y\\``", [("y", "/s/b/c"), ("x $()", "/s/b"), ("a $()", "/s")]),
                ("for q in $(cd a; x); do cd b; y; done; z", [("x", "/s/a"), ("y", "/s/b"), ("z", "/s/b")])):
            with self.subTest(command):
                self.assertEqual([(" ".join(o.words), o.here) for o in r.offers(command, "/s")], want)
        self.assertEqual([o.typed for o in r.offers("nice x \"$(sudo y 'b c' >f)\" >\"`z  1`\" 'd'", "/s")],
                         ["> f", "> /s/f", "y 'b c' >f", "z  1", "> $()", "x \"$()\" >\"$()\" 'd'"])

    def test_a_program_a_substitution_may_leave_out(self):
        self.offers([("$(a) x", ["a", "$() x"]), ("$(a) {x,} y", ["a"]), ("$(a)/b x", ["a", "$()/b x"]), ("$(awk '{print $1, $2}' f)/x y", ["awk {print $1, $2} f", "$()/x y"]),
                     ("sudo -u $(a) x", ["a", "x"])])

    def test_the_folder_a_cd_leaves_and_the_text_as_typed(self):
        for command, want in (
                ("cd a; x; cd ../b; y", [("x", "/s/a"), ("y", "/s/b")]), ("(cd a && x); y", [("x", "/s/a"), ("y", "/s")]),
                ("{ cd /a; }; (x; (cd b; y); z)", [("x", "/a"), ("y", "/a/b"), ("z", "/a")]),
                ('cd "$X"; cd -; popd; x', [("x", "/s")]), ("pushd -n /a; command cd b; x", [("x", "/a/b")]),
                ("a |& sudo x 'b c' >f | y", [("a", "/s"), ("> f", "/s"), ("> /s/f", "/s"), ("x 'b c' >f", "/s"), ("y", "/s")]),
                (">f x; if nice x; then { y; }; fi", [("> f", "/s"), ("> /s/f", "/s"), ("x", "/s"), ("x", "/s"), ("y", "/s")])):
            with self.subTest(command):
                self.assertEqual([(o.typed, o.here) for o in r.offers(command, "/s")], want)

    def test_a_redirect_is_offered_as_typed_and_against_its_folder(self):
        home = os.path.expanduser("~")
        for command, want in (
                ("echo x > a; echo x >> b; echo x >| c; echo x &> d; echo x &>> e; echo x 1<> f; echo x >& g",
                 ["> a", "> /s/a", ">> b", ">> /s/b", "> c", "> /s/c", "> d", "> /s/d", ">> e", ">> /s/e", "> f", "> /s/f", "> g", "> /s/g"]),
                ("cat < f; cat <&3; cat <<< x; cat 2>/dev/null; cat >/dev/stdout; cat >/dev/stderr; cat >/dev/tty; cat >/dev/fd/1", []),
                ("ls 2>&1 >&2 >&-; echo a > >(cat)", []),
                ("echo a > 5", ["> 5", "> /s/5"]),
                ("echo a >& '1'", ["> 1", "> /s/1"]),
                ("echo a > $'/dev/null\\n'", ["> /dev/null\n"]),
                ("x=1 > f; > g; test -f a && > h", ["> f", "> /s/f", "> g", "> /s/g", "> h", "> /s/h"]),
                ("(a) > p; { a; } > q; if a; then b; fi > r; while a; do b; done > s; for x in a; do b; done > t; [[ a ]] > u",
                 ["> p", "> /s/p", "> q", "> /s/q", "> r", "> /s/r", "> s", "> /s/s", "> t", "> /s/t", "> u", "> /s/u"]),
                ("echo a > ~/x.plist", ["> ~/x.plist", f"> {home}/x.plist"]),
                ("echo a > '~/x.plist'", ["> ~/x.plist", "> /s/~/x.plist"]),
                ("echo a >& '~/x.plist'", ["> ~/x.plist", f"> {home}/x.plist", "> /s/~/x.plist"]),
                ("echo a >& '$f'", ["> $f", "> /s/$f"]),
                ('echo a >& "$f"', ["> $f"]),
                ("echo a >& '*.plist'", ["> *.plist", "> /s/*.plist"]),
                ("echo a > ~/d/$(hostname).plist", ["> ~/d/$().plist"]),
                ('echo a > "$(echo ~)/d/x.plist"', ["> $()/d/x.plist"]),
                ("echo a > {live,x}.plist", ["> live.plist", "> /s/live.plist", "> x.plist", "> /s/x.plist"]),
                ("echo a > '{live,x}.plist'", ["> {live,x}.plist", "> /s/{live,x}.plist"]),
                ('echo a > "{live,x}.plist"', ["> {live,x}.plist", "> /s/{live,x}.plist"]),
                (r"echo a > \{live,x\}.plist", ["> {live,x}.plist", "> /s/{live,x}.plist"]),
                ("echo a > f{1..3}", ["> f1", "> /s/f1", "> f2", "> /s/f2", "> f3", "> /s/f3"]),
                ("echo a > f{01..02}", ["> f01", "> /s/f01", "> f02", "> /s/f02"]),
                ("echo a > f{c..a}", ["> fc", "> /s/fc", "> fb", "> /s/fb", "> fa", "> /s/fa"]),
                ("echo a > /dev/{null,disk2}", ["> /dev/disk2"]),
                ("echo a > ~/{a,'b'}", ["> ~/a", f"> {home}/a", "> ~/b", f"> {home}/b"]),
                ("echo a > {a,{b,c}}", ["> a", "> /s/a", "> b", "> /s/b", "> c", "> /s/c"]),
                ("echo a > ${x:-a,b}", ["> ${x:-a,b}"]),
                ('echo a > $$"a"', ["> $$a"]),
                ("echo a > {foo}", ["> {foo}", "> /s/{foo}"]),
                ("echo a > {a,b", ["> {a,b", "> /s/{a,b"])):
            with self.subTest(command):
                self.assertEqual([t for t, _ in redirs(command)], want)
        for over in ("echo a > {1..100}", "echo a > " + "{a,b}" * 7, "echo a > " + "{" * 8 + "a,b" + "}" * 8,
                     "echo a > {1.." + "9" * 5000 + "}", "echo a > {" + "0" * 5000 + "1..2}",
                     "echo a > {a..z.." + "9" * 5000 + "}"):
            with self.subTest(over):   # that redirect is main's to judge, and every other offer stands
                self.assertEqual([o.typed for o in r.offers(over + " > ok |& writer", "/s")][:2], ["> ok", "> /s/ok"])
                self.assertEqual([o.typed for o in r.offers(over + " |& writer", "/s")][1:], ["writer"])

    def test_unknown_folder_and_lanes(self):
        home = os.path.expanduser("~")
        for command, want in (
                ("cd /a; cd -; echo > f", ["> f"]),
                ("pushd /a; popd; echo > f", ["> f"]),
                ("cd /a; cd; echo > f", ["> f"]),
                ('cd /a; cd "$X"; echo > f', ["> f"]),
                ('cd /a; cd "$X"; echo > ~/x.plist', ["> ~/x.plist", f"> {home}/x.plist"]),
                ('cd /a; cd "$X"; echo > /dev/./disk2', ["> /dev/./disk2", "> /dev/disk2"]),
                ('cd /a; cd "$X"; cd sub; echo > f', ["> f"]),
                ('cd /a; cd "$X"; cd /b; echo > f', ["> f", "> /b/f"]),
                ("cd /a; pushd +1; echo > f", ["> f"]),
                ("cd /a; cd a b; echo > f", ["> f"]),
                ('cd /a; (cd "$X"); echo > f', ["> f", "> /a/f"]),
                ("cd /a; { cd /b; } > f; echo > g", ["> f", "> /a/f", "> g", "> /b/g"]),
                ("cd /a; (cd /b) > f; echo > g", ["> f", "> /a/f", "> g", "> /a/g"]),
                ("cd /a; cd /b > f; echo > g", ["> f", "> /a/f", "> g", "> /b/g"]),
                ("cd /a; echo $(cd /b; ls) $(echo > f)", ["> f", "> /a/f"]),
                ("echo $(cd /a; ls) $(echo > f)", ["> f", "> /s/f"]),
                ("cd /a; echo $(echo $(cd /b; ls); echo > f)", ["> f", "> /a/f"]),
                ("cd /a && ls & echo > n", ["> n", "> /s/n"]),
                ("cd /a; cd /b && ls & echo > n", ["> n", "> /a/n"]),
                ("cd /a; ls && { cd /b; ls; } & echo > n", ["> n", "> /a/n"]),
                ("{ cd /a; } && { ls; } & echo > n", ["> n", "> /s/n"]),
                ("{ cd /a; }; { ls; } & echo > n", ["> n", "> /a/n"]),
                ("cd /a && (cd /b; ls) & echo > n", ["> n", "> /s/n"]),
                ("if true; then cd /a & echo > n; fi", ["> n", "> /s/n"]),
                ("cd /a | ls; echo > n", ["> n", "> /s/n"]),
                ("cd /a; cd /b | ls; echo > n", ["> n", "> /a/n"]),
                ("cd /a; ls | cd /b; echo > n", ["> n", "> /a/n"]),
                ("{ cd /a; ls; } | cat; echo > n", ["> n", "> /s/n"]),
                ("cd /a; { cd /b; ls; } | cat; echo > n", ["> n", "> /a/n"]),
                ("cd /a | echo $(echo > n)", ["> n", "> /s/n"]),
                ("cd /a; { cd /b; } > f | cat", ["> f", "> /a/f"])):
            with self.subTest(command):
                self.assertEqual([t for t, _ in redirs(command)], want)

    def test_redirect_paths_keep_parent_components(self):
        for command, want in (
                ("cat > link/../note", ["> link/../note", "> /s/link/../note"]),
                ("cat > /a/link/../note", ["> /a/link/../note"]),
                ("cd /a/link; cat > ../note", ["> ../note", "> /a/link/../note"])):
            with self.subTest(command):
                self.assertEqual([t for t, _ in redirs(command)], want)

    def test_padded_positive_ranges_use_both_endpoints(self):
        for target, names in (
                ("note{01..100..200}", ["note001"]),
                ("note{01..100..100}", ["note001"]),
                ("note{01..100..40}", ["note001", "note041", "note081"]),
                ("note{100..01..40}", ["note100", "note060", "note020"]),
                ("note{001..10..20}", ["note001"]),
                ("note{1..001}", ["note001"])):
            with self.subTest(target):
                self.assertEqual([t for t, _ in redirs("cat > " + target)],
                                 [t for name in names for t in ("> " + name, "> /s/" + name)])

    def test_normalized_harmless_devices_offer_no_write(self):
        for target in ("/dev/./null", "/dev//null", "/dev/./stdout", "/dev/./stderr", "/dev/./tty", "/dev/./fd/2"):
            with self.subTest(target):
                self.assertEqual(redirs("cat > " + target), [])
        self.assertEqual(redirs("cd /dev; cat > ./null"), [])
        self.assertEqual(redirs("cat > /dev/link/../null"), [("> /dev/link/../null", "/s")])

    def test_unknown_redirect_policy_uses_the_session_folder(self):
        for command in ("cd /a; cd -P /b; cat > note", 'cd /a; cd "$X"; cat > note',
                        "cd /a; cd -; cat > note", "cd /a; popd; cat > note",
                        "cd /a; echo $(cd -P /b; cat > note)",
                        "cd /a; cd -P /b; echo $(cat > note)"):
            with self.subTest(command):
                self.assertEqual(redirs(command), [("> note", "/s")])

    def test_pushd_without_changing_directory(self):
        for command, want in (
                ("pushd -n /a; cat > note", ["> note", "> /s/note"]),
                ("pushd -n; cat > note", ["> note", "> /s/note"]),
                ("pushd -P /a/..; cat > note", ["> note"]),
                ('cd "$X"; pushd -n /a; cat > note', ["> note"])):
            with self.subTest(command):
                self.assertEqual([t for t, _ in redirs(command)], want)

    def test_physical_cd_leaves_redirect_directory_unknown(self):
        for command, want in (
                ("cd -P /a/..; cat > note", ["> note"]),
                ("cd -Pe /a/..; cat > note", ["> note"]),
                ("cd -LP /a/..; cat > note", ["> note"]),
                ("cd -P /a/..; cd sub; cat > note", ["> note"]),
                ("cd -P /a/..; cd /b; cat > note", ["> note", "> /b/note"]),
                ("cd -L /a/..; cat > note", ["> note", "> /note"])):
            with self.subTest(command):
                self.assertEqual([t for t, _ in redirs(command)], want)

    def test_command_folders_are_separate_from_redirect_certainty(self):
        for command, want in (
                ("cd /a; cd -P /b; writer", ["/b"]),
                ("cd /a; cd -Pe /b; writer", ["/b"]),
                ("cd /a; cd -LP /b; cd sub; writer", ["/b/sub"]),
                ('cd /a; cd "$X"; cd sub; writer', ["/a/sub"]),   # S3's literal command tracking
                ("cd /a; (cd -P /b; writer); writer", ["/b", "/a"]),
                ("cd /a; { cd -P /b; writer; }; writer", ["/b", "/b"]),
                ("cd /a; cd -P /b | writer; writer", ["/b", "/b"]),   # no lane narrows a command's folder
                ("cd /a; cd -P /b && writer & writer", ["/b", "/b"]),
                ("cd /a; cd -P /b; echo $(writer) $(cd /c; writer); writer", ["/b", "/c", "/b"]),
                ("cd /a; (cd -P /b) > $(writer); writer", ["/a", "/a"]),
                ("cd /a; cd -P /b; pushd -n /c; writer", ["/c"])):
            with self.subTest(command):
                self.assertEqual([o.here for o in r.offers(command, "/s") if o.words == ["writer"]], want)

    def test_what_runs_when_a_cd_failed_is_judged_in_the_folder_before_it(self):
        for command, want in (
                ("cd /a || echo > n", ["/s/n"]), ("cd /a || { echo > n; exit 1; }; echo > m", ["/s/n", "/a/m"]),
                ("cd /a || (ls; echo > n); echo > m", ["/s/n", "/a/m"]), ("cd /a || ls | cat > n; echo > m", ["/s/n", "/a/m"]),
                ("cd /a || ls || echo > n", ["/s/n"]), ("cd /a ||\n  # why\n  echo > n", ["/s/n"]),
                ("cd /a || exit 1; echo > m", ["/a/m"]), ("cd /a || exit 1\necho > m", ["/a/m"]),
                ("cd /a || cd /b; echo > m", ["/a/m"]), ("cd /a && ls || echo > n", ["/a/n"]),
                ("cd /b; cd a || { cd c; echo > n; }; echo > m", ["/b/c/n", "/b/a/m"]),
                ("if cd /a; then echo > y; else echo > n; fi; echo > m", ["/a/y", "/s/n", "/a/m"]),
                ("if cd /a; then ls; elif b; then echo > n; else { echo > o; }; fi", ["/s/n", "/s/o"]),
                ("if ! cd /a; then echo > n; exit; fi; echo > m", ["/s/n", "/a/m"]),
                ("if cd /a; then if b; then ls; else echo > y; fi; fi", ["/a/y"]),
                ("(cd /a || exit 1); echo > m", ["/s/m"]), ("(true || cd /a); echo > m", ["/s/m"]),
                ("(cd /a || cd /b) > f; echo > n", ["/s/f", "/s/n"]), ("x || (cd /a || b); echo > n", ["/s/n"]),
                ("if a; then b; else if cd /a; then echo > y; fi; fi", ["/a/y"]),
                ("cd /a || echo > n &\necho > m", ["/s/n", "/s/m"])):
            with self.subTest(command):
                self.assertEqual([t[2:] for t, _ in redirs(command) if t[2] == "/"], want)

    def test_only_the_shells_own_cd_moves_a_redirect(self):
        for command, want in (
                ("sudo -n cd /a; echo > n", ["> n", "> /s/n"]), ("env cd /a; echo > n", ["> n", "> /s/n"]),
                ("command cd /a; echo > n", ["> n"]), ("builtin cd /a; echo > n", ["> n", "> /a/n"]),
                ("cd /a; eval cd /b; echo > n", ["> n"]), ("cd /a; eval ls; echo > n", ["> n", "> /a/n"]),
                ("cd /a &&\nls &\necho > n", ["> n", "> /s/n"]), ("cd /a && # why\n{ ls; } & echo > n", ["> n", "> /s/n"])):
            with self.subTest(command):
                self.assertEqual([t for t, _ in redirs(command)], want)

    def test_zero_step_and_signed_padded_ranges_are_left_out(self):
        for target in ("note{1..1..0}", "note{3..1..0}", "note{a..a..0}", "note{c..a..0}",
                       "note{1..-001..20}", "note{-001..1..20}", "note{-01..-03}", "note{003..-1}"):
            with self.subTest(target):
                self.assertEqual(redirs("cat > " + target), [])
                self.assertEqual(runs("cat > " + target + " |& writer"), ["cat", "writer"])
                self.assertEqual([t for t, _ in redirs("cat > '" + target + "'")], ["> " + target, "> /s/" + target])

    def test_heredoc_substitutions_keep_the_openers_directory(self):
        for first, later in (("/a", "/b"), ("/b", "/a")):
            command = f"cd {first}; cat <<EOF && cd {later}\n$(echo > note)\nEOF\ncat > next"
            self.assertEqual(redirs(command), [("> note", first), (f"> {first}/note", first),
                                               ("> next", later), (f"> {later}/next", later)])
        self.assertEqual(redirs('cd "$X"; cat <<EOF && cd /a\n$(echo > note)\nEOF'), [("> note", "/s")])
        self.assertEqual(redirs("cat <<A <<B\n$(cd /a; echo > f)\nA\n$(echo > g)\nB"),
                         [("> f", "/a"), ("> /a/f", "/a"), ("> g", "/s"), ("> /s/g", "/s")])
        for opener in ("EOF", "'EOF'", '"EOF"', "\\EOF"):
            with self.subTest(opener):
                command = f"cat <<{opener}\n'$(echo > note)' `echo > other`\nEOF"
                self.assertEqual([t for t, _ in redirs(command)],
                                 ["> note", "> /s/note", "> other", "> /s/other"] if opener == "EOF" else [])
        self.assertEqual(redirs("cat <<-EOF\n\t$(echo > note)\n\tEOF"), [("> note", "/s"), ("> /s/note", "/s")])
        self.assertEqual(redirs("cat <<EOF\n\\$(echo > note) <(echo > other)\nEOF"), [])
        self.assertEqual(runs("cat <<EOF\nwriter arg\nEOF"), ["cat"])   # script payloads are S5, not body expansions

    def test_heredoc_limits_leave_the_whole_text_to_main(self):
        for command in ("cat <<EOF", "cat <<EOF\nbody", "cat <<$end\nbody\nEOF",
                        "cat <<EOF\n$(echo > note\nEOF\n)", "cat <<EOF\nline\\\nEOF\nEOF",
                        "cat <<EOF\n" + "$(echo) " * r.MAX_CMDS + "\nEOF",
                        "cat <<EOF\n" + "$(" * (r.MAX_DEPTH + 1) + "echo" + ")" * (r.MAX_DEPTH + 1) + "\nEOF"):
            with self.subTest(command):
                with self.assertRaises(r.Unmodelled):
                    r.offers(command, "/s")

    def test_heredoc_strips_tabs_before_reading_substitutions(self):
        body = '\t$(cat > "note\n\t\tpart")\n'
        command = "cd /a; cat <<-EOF && cd /b\n" + body + "\tEOF\ncat > next"
        self.assertEqual(redirs(command), [("> note\npart", "/a"), ("> /a/note\npart", "/a"),
                                           ("> next", "/b"), ("> /b/next", "/b")])
        self.assertEqual(redirs("cat <<-'EOF'\n" + body + "\tEOF"), [])
        self.assertEqual([t for t, _ in redirs('cat <<EOF\n$(cat > "note\n\tpart")\nEOF')],
                         ["> note\n\tpart", "> /s/note\n\tpart"])
        for body in ("\t$(echo) " * r.MAX_CMDS + "\n", "\t" + "$(" * (r.MAX_DEPTH + 1) + "echo" + ")" * (r.MAX_DEPTH + 1) + "\n"):
            with self.subTest(body[:50]):
                with self.assertRaises(r.Unmodelled):
                    redirs("cat <<-EOF\n" + body + "\tEOF")


class Scripts(unittest.TestCase):
    """S9's direct local scripts. The outer offers survive every unsupported sibling."""

    def table(self, rows, **kw):
        for command, *want in rows:
            with self.subTest(command[:100]):
                self.assertEqual([" ".join(o.words) for o in r.offers(command, "/s", **kw) if o.script], want)

    def test_local_sources(self):
        self.table([("bash <<'EOF'\na b\nsudo c | d\nEOF", "a b", "c", "d"), ("bash <<-'EOF'\n\ta\n\tEOF", "a"),
                    ("bash <<< 'a; b'", "a", "b"), ("bash -c 'a; b' x y", "a", "b"), ("bash -euo pipefail -c a", "a"),
                    ("bash -c -e a", "a"), ("bash -O extglob -lc a", "a"), ("bash -norc -rcfile f -c a", "a"),
                    ("bash -norc <<EOF\na\nEOF", "a"),
                    ("zsh -c -- a", "a"), ("eval a 'b; c'", "a b", "c"), ("eval -- a", "a"), ("sudo -u r bash -c a", "a"),
                    ("bash -s -- x y <<EOF\na\nEOF", "a"), ("bash - <<EOF\na\nEOF", "a"), ("bash -- <<EOF\na\nEOF", "a"),
                    *((f"bash {name} x 0<<EOF\na\nEOF", "a") for name in r.STDIN_NAMES),
                    ("cat <<EOF | sudo bash -eu\na\nEOF", "a"), ("sudo /bin/cat <<< a |& bash", "a"), ("<<< a | bash", "a"),
                    ("for x in 1; do cat <<< a | bash; done", "a"), ("if c; then cat <<< a | bash; fi", "a"),
                    ("{ cat <<< a | bash; }; ! cat <<< b | bash", "a", "b"), ("x=$(bash <<EOF\na\nEOF\n)", "a"),
                    ("bash -c 'bash -c \"a; b\"'", "bash -c a; b", "a", "b"), ("bash <<A <<B\na\nA\nb\nB", "a", "b")])
        self.table([(c,) for c in ("bash f <<EOF\na\nEOF", "bash - f <<< a", "bash 3<<< a", "cat <<< a", "cat - <<< a | bash",
                                  "cat <<< a | tee f | bash", "(cat <<< a) | bash", "{ cat <<< a; } | bash", "cat <<< a | (bash)",
                                  "cat <<< a | xargs bash", "cat <<< a | exec -a ordinary xargs bash", "xargs cat <<< a | bash", "ssh h bash <<< a",
                                  "bash", "bash -c", "su -c a")])

    def test_unquoted_expansions_and_tabs(self):
        self.table([("bash <<EOF\nx=\\$(a)\nb \\`c\\` \\\\ $y\nEOF", "a", "c", "b $()  $y"),
                    ("bash <<'EOF'\nx=$(a)\nEOF", "a"), ("bash <<EOF\nb $(a) c\nEOF", "b $() c"),
                    ("bash <<EOF\na \\\\$(b)\nc\nEOF", "a $()", "c"), ("bash <<EOF\na \\\\`b`\nc\nEOF", "a $()", "c"),
                    ("bash <<-'EOF'\na 'b\n\tc'\n\tEOF", "a b\nc"), ("bash <<EOF\na \\$$(b)\nc\nEOF", "a $$()", "c")])
        # a backslash or a `$` the quotes leave right before a substitution neither escapes nor joins it
        for typed, seen in ((r"\\$(b)", "$()"), (r"\$$(b)", "$$()"), (r"\\\$$(b)", "$$()"), (r"\\\\$(b)", r"\$()"), ("x$(b)", "x$()")):
            self.table([(f'{shell} "a {typed}; c"', f"a {seen}", "c") for shell in ("bash <<<", "bash -c", "eval")])
        for typed, seen in ((r"\\$(b)", "a $()"), (r"\$$(b)", "a $$()")):   # an inner backtick pair takes one more backslash off
            self.table([(f'{shell} "x=\\`a {typed}\\`; c"', seen, "c") for shell in ("bash <<<", "bash -c", "eval")])
        self.table([("bash -c \"a '\\\\$(b)'\"", "a \\$()"), ('bash -c "$(b) c; d > $(e)"', "$() c", "> $()", "d")])
        self.assertEqual([o.words for o in r.offers("bash <<EOF\nb $(a) c\nEOF", "/s")], [["a"], ["bash"], ["b", "$()", "c"]])

    def test_options_and_wrapper_operands(self):
        for option in ("--help", "--version", "-help", "-version"):
            self.table([(f"bash {option} <<'EOF'\npwd\nEOF",)])
        self.table([(f"bash {option} <<'EOF'\npwd\nEOF", "pwd") for option in
                    ("-s -help", "-s -version", "--rcfile --help", "--init-file --version", "-rcfile -n")])
        self.table([(f"{wrapper} bash <<< a", "a") for wrapper in ("exec -a xargs", "exec -a ordinary", "sudo -u xargs")])
        self.table([("exec -a xargs cat <<< a | bash", "a")])
        self.table([(f"bash {options} <<< a", "a") for options in   # an `o` takes the next word wherever it stands in its cluster
                    ("-oe pipefail", "-oeu pipefail", "-Oe extglob", "-oO pipefail extglob")])
        self.table([(f"bash {options} a", "a") for options in ("-c -oe pipefail", "-oc pipefail", "+c")])
        self.table([("bash -oe pipefail f <<< a",), ("zsh -oe f <<< a",)])
        self.table([(line, "a") for line in ("sh -norc <<< a", "sh -login <<< a", "sh -norc -c a", "zsh -O -c a", "zsh -fO -c a", "zsh -c -O a")])
        names, given = [], ["exec", "-a", "xargs", "bash"]
        self.assertEqual(r.program_at(given, given, names), 3)
        self.assertEqual(names, ["exec"])
        for given, expected in ((["-euo", "noexec", "+n"], ["-eu", "-o", "noexec", "+n"]),
                                (["-nO", "-euo", "+eo", "noexec"], ["-n", "-O", "-euo", "+e", "+o", "noexec"]),
                                (["--rcfile", "--help", "-n"], ["--rcfile", "--help", "-n"])):
            seen = []
            r.shell_script(["bash", *given], lambda options: seen.append(options) or False)
            self.assertEqual(seen, [expected])
        self.table([("bash -o -c file <<< a",), ("bash -O -s file <<< a",)])   # valued operands are never flags

    def test_folders_and_script_grammar(self):
        def heres(command):
            return [(o.words, o.here) for o in r.offers(command, "/s") if o.script]
        self.assertEqual(heres("cd /d; bash <<'EOF' && cd /e\na > f\ncd g; b\nEOF"),
                         [([">", "f"], "/d"), ([">", "/d/f"], "/d"), (["a"], "/d"), (["b"], "/d/g")])
        self.assertEqual(heres('cd /d; cd "$x"; bash -c "a > f"; b'), [([">", "f"], "/s"), (["a"], "/d")])
        self.assertEqual([o.here for o in r.offers("bash -c 'cd /d'; a", "/s")], ["/s", "/s"])
        self.assertEqual(heres("cd /d | x; bash -c a"), [(["a"], "/d")])   # the folder main has for the shell itself
        self.table([("sh <<'EOF'\neval '[[ a ]]; c'\nEOF",), ("bash <<'EOF'\neval '[[ a ]]; c'\nEOF", "eval [[ a ]]; c", "c")])
        for form in ("a &>f b", "a &>>f b", "[[ a || b ]]", "a $'b'", "a '${${x}}'"):
            for shell in ("sh", "dash", "/bin/ksh"):
                self.table([(f"{shell} <<'EOF'\n{form}\nc\nEOF",)])

    def test_shared_caps_and_sibling_survival(self):
        deep = "a"
        for _ in range(7):
            deep = "bash -c " + shlex.quote(deep)
        self.assertNotIn("a", [o.words[0] for o in r.offers(deep, "/s") if o.script])
        self.assertIn("a", [o.words[0] for o in r.offers(shlex.split(deep)[2], "/s") if o.script])
        self.table([("bash <<'A'\n" + "a\n" * 399 + "A\nbash -c kept", "kept"),
                    ("bash <<'A'\npartial\ncase x in a) b;; esac\nA\nbash -c kept", "kept")])
        held = lambda n: "bash <<'A'\n" + ("#" * 99 + "\n") * 400 + "b\nbash <<'B'\n" + ("#" * 99 + "\n") * (n // 100) + "c\nB\nA"
        self.table([(held(15_000), "b", "bash", "c"), (held(45_000), "b", "bash")])
        for padding in ("#" * 6000, "\n" * 2200):   # nested text shares the line-square and blank-run sums
            self.table([("bash <<'A'\nbash <<'B'\n" + padding + "\nchild\nB\nA\nbash -c kept", "bash", "kept")])
        with self.assertRaises(r.Unmodelled):
            r.offers("bash <<'A'\n" + "#\n" * 50_001 + "A", "/s")
        spent = "bash -c 'a > {1..60}'; b > {1..60}"
        self.assertEqual(sum(o.anchored and not o.script for o in r.offers(spent, "/s")), 120)
        original = r._move
        def moving(prog, args, *rest):
            if args == ["/fault"]:
                raise ValueError("script fault")
            return original(prog, args, *rest)
        with mock.patch.object(r, "_move", side_effect=moving):
            self.table([("bash -c " + shlex.quote("bash -c child; partial; cd /fault") + "; bash -c kept", "kept")])
            half, again = "a\n" * 250, "b\n" * 250   # the second fits only where the first gave back what it spent
            self.table([(f"bash <<'A'\n{half}cd /fault\nA\nbash <<'B'\n{again}B", *["b"] * 250),
                        (f"bash <<'A'\n{half}A\nbash <<'B'\n{again}B", *["a"] * 250)])

    def test_home_folders_are_looked_up_once_and_to_a_cap(self):
        asked = []
        with mock.patch.object(r.os.path, "expanduser", side_effect=lambda name: asked.append(name) or "/h/" + name[1:]), \
                mock.patch.object(r, "MAX_HOMES", 2):
            got = [o.words[1] for o in r.offers("bash -c 'a > ~u/x > ~u/y > ~v > ~w/z'", "/s") if o.anchored]
            own = [o.words[1] for o in r.offers("a > ~u > ~v > ~w; bash -c 'a > ~x > ~y > ~z'", "/s") if o.anchored]
        self.assertEqual(asked, ["~u", "~v", "~u", "~v", "~w", "~x", "~y"])
        self.assertEqual(got, ["~u/x", "/h/u/x", "~u/y", "/h/u/y", "~v", "/h/v", "~w/z"])
        self.assertEqual(own, ["~u", "/h/u", "~v", "/h/v", "~w", "/h/w", "~x", "/h/x", "~y", "/h/y", "~z"])   # the command's own are never cut

    def test_printed_sources(self):
        self.table([("echo a 'b; c' |& bash", "a b", "c"), ("echo -e 'a\\nb' | bash", "a", "b"), ("echo 'a\\nb' | bash", "anb", "a", "b"),
                    ("echo -E 'a\\nb' | bash", "anb"), ("echo 'a\\x20b' | bash", "ax20b"), ("printf 'a\\nb\\n' | bash", "a", "b"),
                    ("printf -- '%s x%%\\n' a b | bash", "a x%", "b x%"), ("printf 'bash -c %q' 'a; b' | bash", "bash -c a; b", "a", "b"),
                    ("printf '%b' 'a\\nb' | bash", "a", "b"), ("printf '%s\\n%b' 'a\\x20' b | bash", "ax20", "b"), ("printf %s | bash",),
                    ("printf '%d %i\\n' 5 -7 | bash", "5 -7"), ("for x in 1; do echo a | bash; done", "a"),
                    ("{ echo a | bash; }; ! echo b | bash; if c; then echo d | bash; fi", "a", "b", "d"),
                    ("sudo echo a | sudo bash -s x", "a"), ("x | xargs echo a | bash", "a"), ("echo a | cat <<< b | bash", "b"),
                    ("echo a | bash <<< b", "b", "a"), ("echo 'a \\$b' | bash", "a $b"), ("echo \"a $(b)\" | bash", "a $()"),
                    ("echo -e \"$(b)\\nc\" | bash", "$()", "c"), ("printf '%s' \"a \\\\$(b)\" | bash", "a $()"),
                    ("echo -e 'a \\?\\nb' | bash", "a ?", "b"),   # `\\"`, `\\'` and `\\?` are escapes to a format alone
                    ("echo -e 'a \\\"b\\\"\\nc' | bash", 'a "b"', "c"), ("printf '%b' 'a \\\"b\\\"\\nc' | bash", 'a "b"', "c"),
                    ("echo 'a \\\"b\\\"\\nc' | zsh", 'a "b"nc', 'a "b"', "c"), ("echo -e \"a \\\\'b\\nc\" | bash", "a 'b", "c"),
                    ("printf a | bash --rcfile --help", "a"), *((f"printf sample | bash -s {o}", "sample") for o in ("-help", "-version"))])
        self.table([(c,) for c in ("echo a | tee f | bash", "(echo a) | bash", "{ echo a; } | bash", "echo a | (bash)", "[[ a ]] | bash",
                                  "echo a | cat", "echo a | bash f", "echo a | xargs bash", "echo a | exec -a ordinary xargs bash", "printf | bash",
                                  "printf -v x a | bash", "printf %x 1 | bash", "printf %.0s a | bash", "printf 'a\\040b' | bash", "printf 'a\\\"b' | bash", "printf a% | bash",
                                  "printf %b 'a\\c' | bash", "echo -e 'a\\x20b' | bash", "echo a | ssh h", "echo a; bash",
                                  *(f"printf sample | bash {o}" for o in ("--help", "--version", "-help", "-version")))])
        self.table([("echo a | bash -n",)], parses=lambda options: "-n" in options)

    def test_echo_switches_by_the_shell_that_prints(self):
        def printed(source, shell=""):
            command = f"{shell} <<'EOF'\n{source}\nEOF" if shell else source
            return [" ".join(o.words) for o in r.offers(command, "/s") if o.script == r.PRINTED]
        text, one, two = "'first\\nsecond' | bash", ["firstnsecond"], ["first", "second"]
        for options, bash, zsh in (("-e -E", one, two), ("-eE", one, two), ("-neEn", one, two), ("-E -e -E", one, two), ("-E -e", two, two),
                                   ("-Ee", two, two), ("-nEen", two, two), ("-e", two, two), ("-E", one, one), ("-n", one + two, one + two)):
            with self.subTest(options):
                source = f"echo {options} {text}"
                self.assertEqual(printed(source), bash if bash == zsh else bash + zsh)   # the session's own shell is either
                for shell, want in (("bash", bash), ("zsh", zsh)):
                    self.assertEqual(printed(source, shell), want)
                    self.assertEqual(printed("eval " + shlex.quote(source), shell), want)
                for shell in ("sh", "/bin/dash", "ksh"):   # a Mac's sh prints the switches, and reads the escapes
                    for given in (source, "eval " + shlex.quote(source)):
                        self.assertIn("second", printed(given, shell))
                        self.assertEqual(any(o.startswith("-") for o in printed(given, shell)), "E" in options)
        for program in ("/bin/echo", "env echo"):   # no builtin, so zsh's own rule does not hold
            self.assertLessEqual({*one, "second"}, {*printed(f"{program} -e -E {text}", "zsh")})
        self.assertEqual(printed("echo - 'if a; then b; fi' | bash", "zsh"), ["a", "b"])
        self.assertEqual(printed("echo - 'if a; then b; fi' | bash", "bash"), [])

    def test_printf_operands(self):
        def printed(*args):
            return r.printed(list(args), r._Run("/s", lambda options: False))
        for args, want in ((("item%d", "+7"), "item7"), (("item%i", "-7"), "item-7"), (("item%d",), "item0"), (("item%i", ""), "item0"),
                           (("%d", "9223372036854775807"), "9223372036854775807"), (('echo "%q"', "$(sample)"), r'echo "\$\(sample\)"'),
                           (("%q", "#sample"), r"\#sample"), (("%q", "a; b"), r"a\;\ b"), (("%q", ""), "''"), (("a", "b", "c"), "a"),
                           (("%s-%s ", "a", "b", "c"), "a-b c- ")):
            self.assertEqual(printed(*args), [want])
        for form, values in (("%d", ("010", "-010", "x", "7x", "9223372036854775808", "-9223372036854775808", "1" * 100, "\u0665")),
                             ("%q", ("a\nb", "~", "!", ",", "=", "\u00e9", "a#b"))):
            for value in values:
                self.assertEqual(printed(form, value), [])
                self.table([(f"printf {form} {shlex.quote(value)} | bash; bash -c kept", "kept")])

    def test_printed_text_never_spends_an_earlier_class(self):
        many, kept = "printf '%s\\n' " + "a " * 250 + "| bash\n", "bash <<'A'\n" + "b\n" * 200 + "A\n"
        self.table([(many + kept, *["b"] * 200)])   # 250 + 200 commands are over the cap: the later, typed script wins
        # one found in a script behind the producer, and one only a printed script holds, which comes after every typed one
        inner = "bash <<'B'\n" + many + "bash -c 'c; d'\nB\n"
        got = [(" ".join(o.words), o.script) for o in r.offers("echo 'bash -c late' | bash\n" + inner + "bash -c b", "/s") if o.script]
        self.assertEqual([w for w, source in got if source == r.DIRECT][-3:], ["b", "c", "d"])
        self.assertEqual([w for w, source in got if source == r.PRINTED], ["bash -c late", *["a"] * 250, "late"])
        self.assertEqual([source for _, source in got], sorted(source for _, source in got))
        self.assertEqual([(o.words, o.script) for o in r.offers("echo 'a > /f' | bash", "/s") if o.script], [([">", "/f"], 2), (["a"], 2)])
        # a script that is dropped gives back what its `printf`s printed, and takes its printed scripts along
        big = "printf '" + ("#" * 99 + r"\n") * 10 + "%s' " + "'' " * 13 + "| bash\n"
        with mock.patch.object(r, "MAX_CHARS", 20_000):
            self.table([("bash <<'A'\n" + big + "case x in a) b;; esac\nA\n" + big.replace("#", "c") + "echo kept | bash", *["c" * 99] * 130, "kept")])
            run = r._Run("/s", lambda options: False)
            self.assertEqual([len(r.printed(["x" * 300 + "%s", *"a" * n], run)) for n in (40, 40, 1)], [1, 0, 0])

    def test_long_printed_lines_leave_other_scripts_readable(self):
        for form in ("%s" + "tool x " * 300, "tool x " * 300 + "%s", "x" * 6900 + "%s", "%s" + r"\n" * 2700):
            command = "printf " + shlex.quote(form) + " " + "a " * 37 + "| bash; bash -c kept; echo more | bash"
            with self.subTest(form=form[:20]):
                self.assertIsNone(r.over_bound(command))
                with mock.patch.object(r, "Scan", side_effect=r.Scan) as scan:
                    got = r.offers(command, "/s")
                self.assertEqual([len(call.args[0]) for call in scan.mock_calls if call.args][1:], [4, 4])   # the long text is never scanned
                self.assertEqual([o.words for o in got if o.script], [["kept"], ["more"]])
                self.assertEqual([o.words[0] for o in got if not o.script], ["printf", "bash", "bash", "echo", "bash"])


class Bound(unittest.TestCase):
    """The sizes past which the hook reads nothing: over_bound() (S2)."""
    LINES = "echo a line\n" * 1100

    def test_inside(self):
        for command in (
                f"cat > f <<'END-X'\n{self.LINES}END-X\nls", f"cat > f <<\\EOF\n{self.LINES}EOF", f"cat <<A > f <<'B'\na\nA\n{self.LINES}B",
                f"git commit -m \"a\nb\nc\" && cat > f <<'EOF'\n{self.LINES}EOF", f"x \"$(cat <<'EOF'\n{self.LINES}EOF\n)\"",
                f"cat > f <<-EOF\ncat <<-EOF\n{self.LINES}\tEOF\nls", f"cat > f <<'EOF'\n  cat <<-EOF\n{self.LINES}  EOF\nEOF", "",
                f"cat > f <<!\n{self.LINES}!", f"cat > f <<E'O'F\n{self.LINES}EOF", (f"cat > f <<'EOF'\n{self.LINES}EOF\n").replace("\n", "\r\n"),
                "cat > f <<'EOF'\n" + "  -e SOME_VARIABLE=value \\\n" * 1100 + "EOF"):
            with self.subTest(command[:40]):
                self.assertIsNone(r.over_bound(command))

    def test_past_it_by_the_size_named(self):
        for command, name in (
                ("a\n" * 100_001, "characters 200,002 > 200,000"), ("ls" + " " * 199_000, "line lengths squared, summed"),
                ("ls" + "\n" * 3000, "blank runs, summed"), ("$(" * 801, "substitutions opened"), ("cat <<EOF\n" + "`a` " * 801 + "\nEOF", "substitutions opened"),
                ("echo abcdefghijklmnopqrs\n" * 900, "characters outside here-documents"), (self.LINES, "separators"),
                (f"# <<X\n{self.LINES}", "separators"), (f"echo '<<X'\n{self.LINES}X", "separators"), ("a " * 2001, "words"),
                ("cat " + " ".join(f"<<E{k}" for k in range(501)) + "".join(f"\nE{k}" for k in range(501)), "separators"),
                ("  -e SOME_VARIABLE=value \\\n" * 330, "line lengths squared, summed"),
                *((cd + "; x " + "a " * 200, "`cd` levels times words") for cd in (
                    "cd " + "s/" * 500, "c\\d " + "s/" * 500, 'cd "a b/' + "s/" * 500 + '"', "bash -c 'cd " + "s/" * 500 + "'")),
                ("cd " + "s/" * 500 + ";" + "a/b;" * 200, "`cd` levels times words"),
                ("cd " + "s/" * 500 + ";" + "(a/b)" * 200, "`cd` levels times words")):
            with self.subTest(name, command=command[:20]):
                self.assertIn(name, r.over_bound(command) or "")

    def test_each_size_takes_time_by_the_length_alone(self):
        for piece in ("(", "`a", "(`", "')'", "<<'a ", "$'", "cd -a ", "\n\t", '"$(', "<<E\n"):   # a stack searched for its backtick took 53 s
            text = ((piece * 300)[:300] + "\n") * 330 + ("`a" * 150 + "\n") * 330
            start = time.process_time()
            list(r.measures(text))
            with self.subTest(piece):
                self.assertLess(time.process_time() - start, 2)


if __name__ == "__main__":
    unittest.main()
