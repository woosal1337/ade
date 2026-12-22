import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

for inherited in [
    name
    for name in os.environ
    if name.startswith(("GIT_", "PRE_COMMIT", "GITHUB_", "COMMITS_"))
]:
    os.environ.pop(inherited)

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
SPEC = importlib.util.spec_from_file_location(
    "check_source_comments", TOOLS / "check-source-comments.py"
)
checker = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(checker)

FLAGGED = [
    ("a.ts", "const a = 1 // note\n", 1),
    ("a.ts", "/* a */ const b = 2\n/**\n * doc\n */\n", 2),
    ("a.tsx", "export const A = () => <div>{/* x */}</div>\n", 1),
    ("a.mjs", "export default 1\n// x\n", 1),
    ("a.rs", "/// doc\nfn main() {}\n", 1),
    ("a.rs", "/* a /* b */ c */ fn f() {}\n", 1),
    ("a.swift", "let a = 1 // x\n", 1),
    ("a.go", "package a // x\n", 1),
    ("a.c", "int a; /* x */\n", 1),
    ("a.kt", "val a = 1 // x\n", 1),
    ("a.wgsl", "fn f() {} // x\n", 1),
    ("a.css", "a { color: red; } /* x */\n", 1),
    ("a.scss", "a { b: c; } // x\n", 1),
    ("a.json", '{"a": 1} // x\n', 1),
    ("tsconfig.json", '{\n  /* x */\n  "a": 1\n}\n', 1),
    ("a.py", "a = 1  # x\n", 1),
    ("a.py", 'def f():\n    """Doc."""\n    return 1\n', 1),
    ("a.py", '"""Module doc."""\n', 1),
    ("a.sh", "echo hi # x\n", 1),
    ("a.sh", "# x\necho hi\n", 1),
    ("Dockerfile", "FROM a\n# x\nRUN echo a # y\n", 2),
    ("Makefile", "a:\n\techo a # x\n", 1),
    (".env.example", "A=1 # x\n", 1),
    ("a.yml", "# x\na: 1\n", 1),
    ("a.yaml", "a: 1 # x\nb: |\n  text\nc: 2 # y\n", 2),
    ("a.toml", "a = 1 # x\n", 1),
    ("a.sql", "select 1; -- x\n/* y */\n", 2),
    ("a.html", "<p>a</p><!-- x -->\n", 1),
    (".gitignore", "# x\nnode_modules/\n", 1),
    (".editorconfig", "; x\nroot = true\n", 1),
    ("a.tsx", "export const A = () => <Icon size={16} /> {/* spacer */}\n", 1),
    ("a.tsx", "return <Foo {...props} /> // x\n", 1),
    ("a.ts", "const mid = width! / 2 // center\n", 1),
    ("a.ts", "const h = i++ / 2 // half\n", 1),
    (
        "a.yml",
        "steps:\n  - run: |\n      npm ci\n    # build\n    working-directory: web\n",
        1,
    ),
    ("a.yml", "jobs:\n  - run: |\n      a\n    env:\n      A: 1 # x\n", 1),
    ("a.py", "x = 1\n'''\nold_code()\n'''\n", 1),
    ("a.py", 'class A:\n    x: int = 1\n    """The x."""\n', 1),
    ("a.sh", "mask=$(( 1 << bit ))\n# c\n", 1),
    ("a.sh", 'msg="$(printf "%s\'s" "$u")"\n# c\n', 1),
    ("a.sh", "cat <<END-OF-TEXT\n# body\nEND-OF-TEXT\n# c\n", 1),
    ("nginx.conf", "listen 80; # public\n", 1),
    ("a.html", "<script>\n// x\n</script><style>/* y */</style>\n", 2),
    ("a.properties", "! x\na=1\n", 1),
    ("go.mod", "module a // x\n", 1),
    ("a.yml", '"run": |\n  # c\n', 1),
    ("a.yml", "steps:\n  - run: |\n      # x\n      echo hi\n  - name: b\n", 1),
    ("a.yml", 'run: |\n  echo "# a"\n  echo b # y\nother: 1 # z\n', 2),
    (
        "a.yml",
        "jobs:\n  a:\n    steps:\n      - run: |\n          cat <<EOF\n          # text\n          EOF\n          # c\n",
        1,
    ),
    ("requirements.txt", "flask # web\n", 1),
    (
        "A.vue",
        '<template><p>{{ a }}</p></template>\n<script setup lang="ts">\nconst a = 1 // x\n</script>\n',
        1,
    ),
    ("A.vue", "<template>\n<!-- x -->\n</template>\n", 1),
    (
        "A.svelte",
        '<p>{a}</p>\n<style lang="scss">\np { color: red; } // x\n</style>\n',
        1,
    ),
    ("A.svelte", "<script>\n/* x */\nlet a = 1\n</script>\n", 1),
    ("A.astro", "---\nconst a = 1 // x\n---\n<p>{a}</p>\n", 1),
    ("A.astro", "---\nconst a = 1\n---\n<p>{/* x */}</p>\n", 1),
    ("schema.prisma", "model User {\n  id Int @id // x\n}\n", 1),
    ("schema.graphql", "type User {\n  # x\n  id: ID!\n}\n", 1),
    ("main.tf", 'resource "a" "b" {} # x\n// y\n/* z */\n', 3),
    ("a.rb", "puts 1 # x\n=begin\nold\n=end\n", 2),
    ("Gemfile", "gem 'rails' # x\n", 1),
    ("a.php", "<?php\n$a = 1; // x\n# y\n/* z */\n", 3),
    ("a.lua", "local a = 1 -- x\n--[==[\nold\n]==]\n", 2),
    ("a.luau", "local a = 1 --[[ x ]]\n", 1),
    ("a.ps1", "Write-Host 1 # x\n<#\nold\n#>\n", 2),
    ("flow.mmd", "graph TD\n%% x\nA --> B\n", 1),
    ("app.service", "[Unit]\n# x\nDescription=App\n", 1),
    ("api.Dockerfile", "FROM a\n# x\n", 1),
    ("PrivacyInfo.xcprivacy", "<plist><!-- x --></plist>\n", 1),
    (".kamal/secrets.production", "A=$(op read x) # x\n", 1),
    ("env.example", "A=1 # x\n", 1),
    ("packaging/cuda-requirements.in", "torch # x\n", 1),
    ("dev-requirements.txt", "pytest # x\n", 1),
    ("queries/highlights.scm", "(identifier) @variable ; x\n", 1),
    ("dist/app.iss", '; x\n#define Name "App"\n', 1),
    ("dist/app.rc", '// x\nIDI_ICON1 ICON "a.ico"\n', 1),
    ("dist/app.desktop", "# x\n[Desktop Entry]\n", 1),
    ("a.rb", "expect(out).to eq(<<~TEXT) # x\n  hello\nTEXT\n", 1),
    (
        "a.rb",
        "class Foo\n  class <<self\n    # x\n    def bar\n      self.baz\n    end\n  end\nend\n",
        1,
    ),
    (
        "A.vue",
        '<template>\n  <style-picker v-model="s" />\n</template>\n<script setup>\nconst s = ref() // c\n</script>\n<style>\n.a{}\n</style>\n',
        1,
    ),
    ("A.astro", "<p>{x /* c */}</p>\n", 1),
    ("A.astro", "<p>{/* c */ x}</p>\n", 1),
    ("A.astro", "<ul>{items.map((i) => (\n  // c\n  <li>{i}</li>\n))}</ul>\n", 1),
    ("a.ps1", 'cmd /c echo `"quoted`"\n# c1\n$x = "a"\n', 1),
    ("main.tf", "a = <<EOF\r\n# text\r\nEOF\r\n# c\r\n", 1),
    ("a.php", "<?php\n$s = <<<EOT\n  # text\n  EOT;\n# c\n", 1),
]

CLEAN = [
    ("a.ts", 'const u = "https://example.com"\n'),
    ("a.ts", "const u = 'a // b'\n"),
    ("a.ts", "const t = `// ${a} /* b */`\n"),
    ("a.ts", "const r = /\\/\\//g\n"),
    ("a.ts", "const d = a / b / c\n"),
    ("a.ts", "if (x) return /a\\/\\/b/.test(s)\n"),
    ("a.tsx", "export const A = () => <a href={u}>https://example.com</a>\n"),
    ("a.tsx", "export const B = () => <p>Don't stop</p>\n"),
    ("a.rs", "fn f<'a>(s: &'a str) -> &'a str { \"//\" }\n"),
    ("a.rs", 'let s = r#"// x"#;\nlet c = \'/\';\nlet m = "a\n// b";\n'),
    ("a.swift", 'let s = """\n// x\n"""\nlet r = #"// x"#\n'),
    ("a.go", "var s = `// x`\n"),
    ("a.css", "a { background: url(http://example.com/a.png); }\n"),
    ("a.scss", "a { background: url(http://example.com/a.png); }\n"),
    ("a.json", '{"a": "// x", "b": "/* y */"}\n'),
    ("a.py", "#!/usr/bin/env python3\nprint('# x')\n"),
    ("a.sh", '#!/bin/sh\necho "$#" "${#a[@]}" \'a # b\' a#b\n'),
    ("a.sh", "cat <<'EOF'\n# x\nEOF\necho done\n"),
    ("a.sh", 'echo "a\n# b"\n'),
    (
        "a.yml",
        "url: http://example.com/a#b\ndescription: |\n  # x\n  echo hi\nb: 'a # b'\n",
    ),
    ("a.yml", "steps:\n  - text: |\n      # x\n      echo hi\n  - name: b\n"),
    ("a.toml", 'a = "#x"\nb = """\n# x\n"""\n'),
    ("a.sql", "select '--' as a;\n"),
    (".gitignore", "a#b\n"),
    ("a.scss", "@import url(//fonts.googleapis.com/css);\n"),
    ("a.yml", "- |\n  # text\n- b\n"),
    ("a.py", 'x = "a"\nprint("b" "c")\n'),
    ("a.py", "def first[T = int](x: T) -> T:\n    return x\n"),
    ("a.sh", "cat <<EOF | grep x\n# body\nEOF\n"),
    ("a.sh", "out=$(cat <<'EOF'\n# body\nEOF\n)\n"),
    (
        "A.vue",
        '<template><a href="https://example.com">x</a></template>\n<script>\nconst u = "//"\n</script>\n',
    ),
    (
        "A.svelte",
        "<style>\na { background: url(http://example.com/a.png); }\n</style>\n",
    ),
    ("A.astro", "---\nconst u = 'https://example.com'\n---\n<a href={u}>link</a>\n"),
    (
        "schema.prisma",
        'model User {\n  url String @default("https://example.com")\n}\n',
    ),
    ("schema.graphql", '"""\nA user. # not a comment\n"""\ntype User { id: ID! }\n'),
    ("main.tf", 'url = "https://example.com/#a"\nbody = <<EOF\n# text\nEOF\n'),
    ("a.rb", 'puts "a #{b} # c"\ntext = <<~EOS\n  # text\nEOS\n'),
    ("a.php", "<?php\n#[Route('/a')]\nfunction a() { return '#x'; }\n"),
    ("a.lua", 'local s = [[\n-- text\n]]\nlocal t = "--"\n'),
    ("a.ps1", "$s = @\"\n# text\n\"@\n$t = '# x'\n"),
    ("flow.mmd", "%%{init: {'theme': 'dark'}}%%\ngraph TD\nA --> B\n"),
    ("api.Dockerfile", "FROM a\nRUN echo '# x'\n"),
    ("queries/highlights.scm", '((string) @s (#match? @s ";"))\n'),
    (
        "a.rb",
        'message = "Hello #{user.name},\n  your order #{order.id} has shipped."\n',
    ),
    ("a.rb", "items <<item\nitem2 = 1\n"),
    ("a.php", '<?php\n$css = "\n  .a { color: #fff; }\n";\n'),
    ("A.svelte", "{#if a}\n<p>{b}</p>\n{:else}\n<p>c</p>\n{/if}\n"),
    ("A.astro", "---\n---\n<p>a</p>\n<hr>\n---\n"),
    ("a.lua", "local n = #t\n"),
]


class Comments(unittest.TestCase):
    def test_comments_are_found(self):
        for name, text, count in FLAGGED:
            with self.subTest(name=name, text=text):
                self.assertEqual(len(checker.comments(name, text)), count)

    def test_markers_in_literals_are_not_comments(self):
        for name, text in CLEAN:
            with self.subTest(name=name, text=text):
                self.assertEqual(checker.comments(name, text), [])

    def test_line_and_text_are_reported(self):
        self.assertEqual(checker.comments("a.ts", "a()\nb() // c\n"), [(2, "// c")])

    def test_directive_must_match_the_whole_comment(self):
        directives = [r"// @ts-expect-error"]
        text = "// @ts-expect-error\nx()\n"
        self.assertEqual(checker.comments("a.ts", text, directives), [])
        text = "// @ts-expect-error because\nx()\n"
        self.assertEqual(len(checker.comments("a.ts", text, directives)), 1)

    def test_unknown_type_is_an_error(self):
        with self.assertRaises(ValueError):
            checker.comments("a.nim", "echo 1\n")

    def test_documents_assets_and_exclusions_are_exempt(self):
        for name in (
            "README.md",
            "docs/a.md",
            "logo.png",
            "LICENSE",
            "bun.lock",
            "openspec/specs/.gitkeep",
            ".agents/skills/.openspec-target",
            "go.sum",
            "pkg/py.typed",
            "App.xcodeproj/project.pbxproj",
            "logs/events.jsonl",
            "data/rows.ndjson",
            "docs/plan.docx",
            "keys/deploy.pub",
            "docs/run.log",
            "packaging/THIRD_PARTY_NOTICES",
        ):
            self.assertTrue(checker.exempt(name, []), name)
        self.assertFalse(checker.exempt("requirements.txt", []))
        self.assertTrue(checker.exempt("docs/functional-requirements.txt", []))
        self.assertFalse(checker.exempt("requirements/base.txt", []))
        self.assertFalse(checker.exempt("dev-requirements.txt", []))

    def test_interpreter_lines(self):
        cases = {
            "#!/usr/bin/env -S uv run --script\n": checker.python,
            "#!/usr/bin/env -S npx tsx\n": checker.JS,
            "#!/usr/bin/env -u FOO bash\n": checker.shell,
            "#!/usr/bin/env -C /tmp bash\n": checker.shell,
            "#! /bin/sh\n": checker.shell,
            "#!/usr/bin/python3.12\n": checker.python,
        }
        for line, reader in cases.items():
            with self.subTest(line=line):
                self.assertIs(checker.interpreter(line), reader)
        self.assertTrue(checker.exempt("src/gen/a.ts", ["src/gen/*"]))
        self.assertFalse(checker.exempt("src/a.ts", ["src/gen/*"]))


class Gate(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        (self.root / "README.md").write_text("# Title\n")

    def tearDown(self):
        self.folder.cleanup()

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def test_clean_project_passes(self):
        self.write("src/a.ts", "export const a = 1\n")
        self.assertEqual(checker.check(self.root), [])

    def test_comment_fails_with_its_location(self):
        self.write("src/a.ts", "export const a = 1\n// x\n")
        self.assertEqual(checker.check(self.root), ["src/a.ts:2: // x"])

    def test_untracked_name_that_is_not_utf8_is_checked(self):
        name = os.fsdecode(b"caf\xe9.ts")
        try:
            self.write(name, "// x\n")
        except (OSError, UnicodeError):
            self.skipTest("The file system takes only UTF-8 names.")
        self.assertEqual(checker.check(self.root), [name + ":1: // x"])

    def test_unknown_type_fails(self):
        self.write("src/a.nim", "echo 1\n")
        errors = checker.check(self.root)
        self.assertEqual(len(errors), 1)
        self.assertIn("src/a.nim", errors[0])

    def test_project_exceptions_apply(self):
        self.write("src/gen.ts", "// generated\n")
        self.write("src/a.ts", "// @ts-expect-error\nx()\n")
        self.write("src/a.nim", "echo 1\n")
        exceptions = {
            "directives": ["// @ts-expect-error"],
            "exclude": ["src/gen.ts", "src/*.nim"],
        }
        project = {"quality": {"source_comments": exceptions}}
        self.write("PROJECT.json", json.dumps(project))
        self.assertEqual(checker.check(self.root), [])

    def trust_main(self, project):
        self.write("PROJECT.json", json.dumps(project))
        identity = ["-c", "user.name=T", "-c", "user.email=t@example.com"]
        git = ["git", "-C", str(self.root), *identity, "-c", "commit.gpgsign=false"]
        subprocess.run([*git, "add", "PROJECT.json"], check=True)
        subprocess.run([*git, "commit", "-q", "-m", "Start"], check=True)
        subprocess.run(
            [*git, "update-ref", "refs/remotes/origin/main", "HEAD"], check=True
        )

    def test_branch_cannot_widen_its_exceptions(self):
        rules = {"directives": [], "exclude": []}
        self.trust_main({"quality": {"source_comments": rules}})
        widened = {"directives": [".*"], "exclude": ["src/*"]}
        self.write(
            "PROJECT.json", json.dumps({"quality": {"source_comments": widened}})
        )
        self.write("src/a.ts", "// x\n")
        self.assertEqual(checker.check(self.root), ["src/a.ts:1: // x"])

    def widen(self, **extra):
        widened = {"directives": [".*"], "exclude": ["src/*"]}
        project = {"quality": {"source_comments": widened}, **extra}
        self.write("PROJECT.json", json.dumps(project))
        self.write("src/a.ts", "// x\n")

    def test_branch_cannot_pick_its_base(self):
        self.trust_main({"quality": {"source_comments": {"directives": []}}})
        self.widen(github={"default_branch": "nope"})
        self.assertEqual(checker.check(self.root), ["src/a.ts:1: // x"])

    def test_null_rules_on_main_are_defined(self):
        self.trust_main({"quality": {"source_comments": None}})
        self.widen()
        self.assertEqual(checker.check(self.root), ["src/a.ts:1: // x"])

    def test_null_lists_on_main_are_empty(self):
        self.trust_main({"quality": {"source_comments": {"directives": None}}})
        self.write("src/a.ts", "// x\n")
        self.assertEqual(checker.check(self.root), ["src/a.ts:1: // x"])

    def test_remote_without_a_base_is_an_error(self):
        url = "https://example.com/a/b.git"
        subprocess.run(
            ["git", "-C", str(self.root), "remote", "add", "origin", url], check=True
        )
        self.widen()
        with self.assertRaises(ValueError):
            checker.check(self.root)

    def test_working_tree_exceptions_apply_until_main_defines_them(self):
        self.trust_main({})
        rules = {"exclude": ["src/gen.ts"]}
        self.write("PROJECT.json", json.dumps({"quality": {"source_comments": rules}}))
        self.write("src/gen.ts", "// generated\n")
        self.assertEqual(checker.check(self.root), [])

    def test_ignored_files_are_not_checked(self):
        self.write(".gitignore", "build/\n")
        self.write("build/a.ts", "// x\n")
        self.assertEqual(checker.check(self.root), [])

    def check_out_link_as_a_file(self, name, target):
        git = ["git", "-C", str(self.root)]
        subprocess.run([*git, "config", "core.symlinks", "false"], check=True)
        self.write(name, target)
        blob = subprocess.run(
            [*git, "hash-object", "-w", name],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        entry = "120000," + blob + "," + name
        subprocess.run(
            [*git, "update-index", "--add", "--cacheinfo", entry], check=True
        )
        subprocess.run([*git, "update-index", "-q", "--refresh"], check=False)

    def test_link_checked_out_as_a_file_is_not_checked(self):
        self.check_out_link_as_a_file(
            ".claude/skills/tool", "../../.agents/skills/tool"
        )
        self.assertEqual(checker.check(self.root), [])

    def test_changed_file_at_a_link_path_is_checked(self):
        self.check_out_link_as_a_file("src/link.ts", "../a.ts")
        self.write("src/link.ts", "// x\n")
        self.assertEqual(checker.check(self.root), ["src/link.ts:1: // x"])

    def test_byte_order_mark_is_not_a_parse_error(self):
        (self.root / "a.py").write_bytes(b"\xef\xbb\xbfx = 1\n")
        self.assertEqual(checker.check(self.root), [])

    def test_extensionless_scripts_use_their_interpreter(self):
        self.write(".githooks/pre-commit", "#!/bin/sh\necho hi # note\n")
        self.write("bin/tool", "#!/usr/bin/env python3\nprint(1)\n")
        self.write(
            "bin/run", "#!/usr/bin/env -S node --no-warnings\nconsole.log(1) // x\n"
        )
        self.assertEqual(
            self.checked(), [".githooks/pre-commit:2: # note", "bin/run:2: // x"]
        )

    def test_unknown_interpreter_fails(self):
        self.write("bin/tool", "#!/usr/bin/env nim\necho 1\n")
        errors = checker.check(self.root)
        self.assertEqual(len(errors), 1)
        self.assertIn("bin/tool", errors[0])

    def test_extensionless_file_without_interpreter_fails(self):
        self.write("Procfile", "web: run\n")
        self.assertIn("Procfile", checker.check(self.root)[0])

    def checked(self):
        return checker.check(self.root)

    def test_line_numbers_stay_fast_on_large_files(self):
        text = "a()\n// x\n" * 20000
        found = checker.comments("a.ts", text)
        self.assertEqual((len(found), found[-1][0]), (20000, 40000))


if __name__ == "__main__":
    unittest.main()
