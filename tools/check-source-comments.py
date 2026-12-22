import io
import re
import subprocess
import sys
import tokenize
from fnmatch import fnmatchcase
from functools import partial
from pathlib import Path, PurePosixPath

import trusted

ROOT = Path(__file__).resolve().parents[1]

DOCUMENTS = {
    ".md",
    ".mdx",
    ".txt",
    ".rst",
    ".adoc",
    ".pdf",
    ".csv",
    ".tsv",
    ".lock",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".avif",
    ".ico",
    ".icns",
    ".svg",
    ".bmp",
    ".tiff",
    ".woff",
    ".woff2",
    ".ttf",
    ".otf",
    ".mp3",
    ".mp4",
    ".m4a",
    ".wav",
    ".mov",
    ".webm",
    ".jsonl",
    ".ndjson",
    ".docx",
    ".xlsx",
    ".pptx",
    ".pages",
    ".numbers",
    ".pub",
    ".pem",
    ".crt",
    ".cer",
    ".log",
}
DOCUMENT_NAMES = (
    "LICENSE*",
    "COPYING*",
    "NOTICE*",
    ".gitkeep",
    ".keep",
    ".openspec-target",
    "go.sum",
    "py.typed",
    "THIRD_PARTY*",
)
GENERATED = {
    ".pbxproj",
    ".xcscheme",
    ".xcworkspacedata",
    ".xcsettings",
    ".storyboard",
    ".xib",
}

DQ = r'"(?:\\[\s\S]|[^"\\\n])*"'
SQ = r"'(?:\\[\s\S]|[^'\\\n])*'"
TRIPLE_DQ = r'"""[\s\S]*?"""'
TRIPLE_SQ = r"'''[\s\S]*?'''"
TEMPLATE = r"`(?:\\[\s\S]|[^`\\])*`"
GO_RAW = r"`[^`]*`"
RUST_RAW = r'(?<![\w])b?r(#*)"[\s\S]*?"\1'
RUST_STRING = r'(?:(?<![\w])b)?"(?:\\[\s\S]|[^"\\])*"'
RUST_CHAR = r"(?<![\w])b?'(?:\\(?:u\{[0-9a-fA-F]{1,6}\}|x[0-9a-fA-F]{2}|.)|[^'\\\n])'"
SWIFT_RAW = r'(#+)("""|")[\s\S]*?\2\1'
TOML_LITERAL = r"'[^'\n]*'"
SQL_SQ = r"'(?:''|[^'])*'"
SQL_DQ = r'"(?:""|[^"])*"'
DQ_MULTI = r'"(?:\\[\s\S]|[^"\\])*"'
SQ_MULTI = r"'(?:\\[\s\S]|[^'\\])*'"
HCL_OPEN = re.compile(r"<<-?([A-Za-z_]\w*)\s*$")
RUBY_OPEN = re.compile(r"<<[~-]?(['\"]?)([A-Za-z_]\w*)\1")
PHP_OPEN = re.compile(r"<<<\s*(['\"]?)([A-Za-z_]\w*)\1\s*$")
RUBY_BLOCK = r"(?m)^=begin\b[\s\S]*?^=end\b[^\n]*"
PHP_ATTRIBUTE = r"#\["
PS_ESCAPE = r"`[\s\S]"
LUA_LONG = r"\[(=*)\[[\s\S]*?\]\1\]"
LUA_BLOCK = r"--\[(=*)\[[\s\S]*?\]\1\]"
PS_HERE = r"@([\"'])\r?\n[\s\S]*?\n\1@"
PS_DQ = r'"(?:`[\s\S]|""|[^"`])*"'
PS_SQ = r"'(?:''|[^'])*'"
C_BLOCK = (("/*", "*/"),)

JS_REGEX = re.compile(r"/(?![*/])(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\n\[])+/[a-z]*")
REGEX_BEFORE = set("(,=:[!&|?{};+-*%>~^")
REGEX_WORDS = {
    "return",
    "typeof",
    "instanceof",
    "in",
    "of",
    "new",
    "delete",
    "void",
    "throw",
    "case",
    "do",
    "else",
    "yield",
    "await",
}
HEREDOC = re.compile(r"<<-?\s*\\?(['\"]?)([A-Za-z_][\w-]*)\1")
PY_STRINGS = {
    "STRING",
    "FSTRING_START",
    "FSTRING_MIDDLE",
    "FSTRING_END",
    "TSTRING_START",
    "TSTRING_MIDDLE",
    "TSTRING_END",
}
EMBEDDED = re.compile(
    r"<(script|style)(?=[\s/>])([^>]*)>(.*?)</\1\s*>", re.DOTALL | re.IGNORECASE
)
STYLE_LANG = re.compile(r"""\blang\s*=\s*["']?(?:scss|sass|less)\b""", re.IGNORECASE)
FRONTMATTER = re.compile(
    r"\A\s*---[ \t]*\r?\n(.*?)^---[ \t]*\r?$", re.MULTILINE | re.DOTALL
)
YAML_KEY = re.compile(r"\s*(?:-\s+)*")
YAML_RUN = re.compile(r"""["']?run["']?\s*:""")
YAML_BLOCK = re.compile(r"(^|[\s:-])[|>][-+0-9]*$")


def block_end(text, start, opening, closing, nested):
    depth, index = 0, start
    while index < len(text):
        if text.startswith(opening, index) and (nested or depth == 0):
            depth, index = depth + 1, index + len(opening)
        elif text.startswith(closing, index):
            depth, index = depth - 1, index + len(closing)
            if depth == 0:
                return index
        else:
            index += 1
    return len(text)


def operand_end(char):
    return char.isalnum() or char in "_$)]"


def regex_allowed(text, index):
    if text[index + 1 : index + 2] == ">":
        return False
    before = index - 1
    while before >= 0 and text[before] in " \t\r\n":
        before -= 1
    if before < 0:
        return True
    char = text[before]
    if char == "!" and before > 0 and operand_end(text[before - 1]):
        return False
    postfix = char in "+-" and text[before - 1 : before] == char
    if postfix and before > 1 and operand_end(text[before - 2]):
        return False
    if char in REGEX_BEFORE:
        return True
    word = re.search(r"[A-Za-z_$][\w$]*$", text[max(0, before - 15) : before + 1])
    return bool(word) and word.group() in REGEX_WORDS


def numbered(text, found):
    result, number, previous = [], 1, 0
    for start, end in found:
        number += text.count("\n", previous, start)
        previous = start
        result.append((number, text[start:end].strip()))
    return result


def lex(
    text,
    strings=(),
    line=(),
    block=(),
    nested=False,
    regex=False,
    extra="",
    not_after=":",
    whole=(),
):
    patterns = [re.compile(pattern) for pattern in strings]
    complete = [re.compile(pattern) for pattern in whole]
    starts = set("\"'`" + extra) | {mark[0] for mark in line}
    starts |= {pair[0][0] for pair in block} | ({"/"} if regex else set())
    trigger = re.compile("[" + re.escape("".join(sorted(starts))) + "]")
    found, index = [], 0
    while (hit := trigger.search(text, index)) is not None:
        index = hit.start()
        match = next((m for m in (p.match(text, index) for p in patterns) if m), None)
        if match:
            index = match.end()
            continue
        comment = next((m for m in (p.match(text, index) for p in complete) if m), None)
        if comment:
            found.append((index, comment.end()))
            index = comment.end()
            continue
        pair = next((p for p in block if text.startswith(p[0], index)), None)
        mark = next((m for m in line if text.startswith(m, index)), None)
        if pair:
            end = block_end(text, index, *pair, nested)
        elif mark and not (mark == "//" and index and text[index - 1] in not_after):
            end = text.find("\n", index)
            end = len(text) if end < 0 else end
        else:
            literal = regex and text[index] == "/" and regex_allowed(text, index)
            match = JS_REGEX.match(text, index) if literal else None
            index = match.end() if match else index + 1
            continue
        found.append((index, end))
        index = end
    return numbered(text, found)


def python(text):
    found, statement = [], []
    for token in tokenize.generate_tokens(io.StringIO(text).readline):
        kind = tokenize.tok_name[token.type]
        if kind == "COMMENT":
            found.append((token.start[0], token.string.strip()))
        elif kind in ("NEWLINE", "ENDMARKER"):
            if statement and all(
                tokenize.tok_name[t.type] in PY_STRINGS for t in statement
            ):
                found.append(
                    (statement[0].start[0], statement[0].string.splitlines()[0])
                )
            statement = []
        elif kind not in ("NL", "INDENT", "DEDENT", "ENCODING"):
            statement.append(token)
    return sorted(found)


def shell(text):
    found, heredocs, stack = [], [], []
    for number, line in enumerate(text.split("\n"), 1):
        if heredocs:
            if line.strip() == heredocs[0]:
                heredocs.pop(0)
            continue
        index = 0
        while index < len(line):
            char, top = line[index], stack[-1] if stack else None
            if top == "'":
                if char == "'":
                    stack.pop()
            elif top == '"':
                if char == "\\":
                    index += 1
                elif char == '"':
                    stack.pop()
                elif line.startswith("$(", index):
                    stack.append("(")
                    index += 1
            elif char == "\\":
                index += 1
            elif char in "'\"":
                stack.append(char)
            elif line.startswith("$((", index) or line.startswith("((", index):
                stack.append("((")
                index += 3 if char == "$" else 2
                continue
            elif top == "((" and line.startswith("))", index):
                stack.pop()
                index += 2
                continue
            elif char == "(":
                stack.append("(")
            elif char == ")" and top == "(":
                stack.pop()
            elif char == "#" and (index == 0 or line[index - 1] in " \t;&|()"):
                found.append((number, line[index:].strip()))
                break
            elif top != "((" and line.startswith("<<", index):
                heredoc = HEREDOC.match(line, index)
                if heredoc and not line.startswith("<<<", index):
                    heredocs.append(heredoc.group(2))
                    index = heredoc.end()
                    continue
            index += 1
    return found


def run_comments(script):
    if not script:
        return []
    first = script[0][0]
    lines = "\n".join(line for _, line in script)
    return [(first + number - 1, comment) for number, comment in shell(lines)]


def yaml(text):
    found, block, script = [], None, None
    for number, line in enumerate(text.split("\n"), 1):
        indent = len(line) - len(line.lstrip(" "))
        if block is not None:
            if not line.strip() or indent > block:
                if script is not None:
                    script.append((number, line))
                continue
            found += run_comments(script)
            block, script = None, None
        index, quote, code = 0, None, line
        while index < len(line):
            char = line[index]
            if quote:
                if (
                    quote == '"'
                    and char == "\\"
                    or (
                        char == quote
                        and quote == "'"
                        and line[index + 1 : index + 2] == "'"
                    )
                ):
                    index += 1
                elif char == quote:
                    quote = None
            elif char in "'\"" and (index == 0 or line[index - 1] in " \t[{,:-"):
                quote = char
            elif char == "#" and (index == 0 or line[index - 1] in " \t"):
                found.append((number, line[index:].strip()))
                code = line[:index]
                break
            index += 1
        if YAML_BLOCK.search(code.rstrip()):
            key = YAML_KEY.match(line).end()
            block = key if ":" in code[key:] else indent
            script = [] if YAML_RUN.match(code[key:]) else None
    return sorted(found + run_comments(script))


def markup(text):
    found = lex(text, block=(("<!--", "-->"),))
    for match in EMBEDDED.finditer(text):
        if match.group(1).lower() == "script":
            inner = JS
        else:
            inner = SCSS if STYLE_LANG.search(match.group(2)) else CSS
        offset = text.count("\n", 0, match.start(3))
        found += [(line + offset, comment) for line, comment in inner(match.group(3))]
    return sorted(found)


def blank(match):
    return "\n" * match.group().count("\n")


def expressions(template):
    found, depth, start, first, line, quote = [], 0, 0, 1, 1, None
    index = 0
    while index < len(template):
        char = template[index]
        if char == "\n":
            line += 1
        if quote:
            if char == "\\":
                index += 1
            elif char == quote:
                quote = None
        elif depth and char in "\"'`":
            quote = char
        elif char == "{":
            if depth == 0:
                start, first = index + 1, line
            depth += 1
        elif char == "}" and depth:
            depth -= 1
            if depth == 0:
                inner = JS(template[start:index])
                found += [(number + first - 1, comment) for number, comment in inner]
        index += 1
    return found


def component(text):
    found = markup(text)
    template = EMBEDDED.sub(blank, text)
    front = FRONTMATTER.match(text)
    if front:
        offset = text.count("\n", 0, front.start(1))
        found += [(line + offset, comment) for line, comment in JS(front.group(1))]
        template = FRONTMATTER.sub(blank, template, count=1)
    return sorted(found + expressions(template))


def without_heredocs(text, opener):
    lines = text.split("\n")
    ends = [line.strip().rstrip(";,)]") for line in lines]
    last = {marker: number for number, marker in enumerate(ends)}
    kept, pending = [], []
    for number, line in enumerate(lines):
        if pending:
            kept.append("")
            if ends[number] == pending[0]:
                pending.pop(0)
            continue
        kept.append(line)
        for match in opener.finditer(line):
            marker = match.groups()[-1]
            if last.get(marker, -1) > number:
                pending.append(marker)
    return "\n".join(kept)


def mermaid(text):
    lines = whole_lines(text, ("%%",))
    return [(number, line) for number, line in lines if not line.startswith("%%{")]


def whole_lines(text, marks):
    return [
        (number, line.strip())
        for number, line in enumerate(text.split("\n"), 1)
        if line.lstrip().startswith(marks)
    ]


JS = partial(lex, strings=(DQ, SQ, TEMPLATE), line=("//",), block=C_BLOCK, regex=True)
C_FAMILY = partial(
    lex, strings=(TRIPLE_DQ, TRIPLE_SQ, DQ, SQ), line=("//",), block=C_BLOCK
)
JSON = partial(lex, strings=(DQ, SQ), line=("//",), block=C_BLOCK)
RUST = partial(
    lex,
    strings=(RUST_RAW, RUST_STRING, RUST_CHAR),
    line=("//",),
    block=C_BLOCK,
    nested=True,
    extra="rb",
)
SWIFT = partial(
    lex,
    strings=(SWIFT_RAW, TRIPLE_DQ, DQ),
    line=("//",),
    block=C_BLOCK,
    nested=True,
    extra="#",
)
GO = partial(lex, strings=(DQ, SQ, GO_RAW), line=("//",), block=C_BLOCK)
CSS = partial(lex, strings=(DQ, SQ), block=C_BLOCK)
SCSS = partial(lex, strings=(DQ, SQ), line=("//",), block=C_BLOCK, not_after=":(")
TOML = partial(lex, strings=(TRIPLE_DQ, TRIPLE_SQ, DQ, TOML_LITERAL), line=("#",))
SQL = partial(lex, strings=(SQL_SQ, SQL_DQ), line=("--",), block=C_BLOCK)
INI = partial(whole_lines, marks=("#", ";"))
PROPERTIES = partial(whole_lines, marks=("#", "!"))
HASH_LINES = partial(whole_lines, marks=("#",))
PRISMA = partial(lex, strings=(DQ,), line=("//",), block=C_BLOCK)
GRAPHQL = partial(lex, strings=(TRIPLE_DQ, DQ), line=("#",))


def hcl(text):
    plain = without_heredocs(text, HCL_OPEN)
    return lex(plain, strings=(DQ,), line=("#", "//"), block=C_BLOCK)


def ruby(text):
    plain = without_heredocs(text, RUBY_OPEN)
    return lex(
        plain, strings=(DQ_MULTI, SQ_MULTI), line=("#",), whole=(RUBY_BLOCK,), extra="="
    )


def php(text):
    plain = without_heredocs(text, PHP_OPEN)
    strings = (PHP_ATTRIBUTE, DQ_MULTI, SQ_MULTI)
    return lex(plain, strings=strings, line=("//", "#"), block=C_BLOCK)


HCL = hcl
RUBY = ruby
PHP = php
LUA = partial(
    lex, strings=(LUA_LONG, DQ, SQ), line=("--",), whole=(LUA_BLOCK,), extra="["
)
POWERSHELL = partial(
    lex,
    strings=(PS_ESCAPE, PS_HERE, PS_DQ, PS_SQ),
    line=("#",),
    block=(("<#", "#>"),),
    extra="@",
)
SCHEME = partial(lex, strings=(DQ,), line=(";",))
INNO = partial(whole_lines, marks=(";", "//"))
INTERPRETERS = {
    **dict.fromkeys(("sh", "bash", "zsh", "ksh", "dash", "fish"), shell),
    **dict.fromkeys(("python", "uv"), python),
    **dict.fromkeys(("node", "bun", "deno", "tsx", "ts-node", "npx"), JS),
    "ruby": RUBY,
    "lua": LUA,
    "pwsh": POWERSHELL,
}

C_SUFFIXES = (
    ".c",
    ".h",
    ".cc",
    ".cpp",
    ".cxx",
    ".hpp",
    ".hh",
    ".m",
    ".mm",
    ".java",
    ".kt",
    ".kts",
    ".cs",
    ".dart",
    ".scala",
    ".gradle",
    ".groovy",
    ".proto",
    ".zig",
    ".glsl",
    ".vert",
    ".frag",
    ".wgsl",
    ".hlsl",
    ".metal",
    ".xcconfig",
    ".strings",
    ".rc",
)
LANGUAGES = {
    **dict.fromkeys((".js", ".mjs", ".cjs", ".jsx", ".ts", ".mts", ".cts", ".tsx"), JS),
    **dict.fromkeys((".json", ".jsonc", ".json5"), JSON),
    **dict.fromkeys((".py", ".pyi"), python),
    **dict.fromkeys(C_SUFFIXES, C_FAMILY),
    ".rs": RUST,
    ".swift": SWIFT,
    ".go": GO,
    ".css": CSS,
    **dict.fromkeys((".scss", ".sass", ".less"), SCSS),
    **dict.fromkeys((".sh", ".bash", ".zsh", ".ksh", ".fish", ".mk", ".conf"), shell),
    **dict.fromkeys((".yml", ".yaml"), yaml),
    ".toml": TOML,
    ".sql": SQL,
    **dict.fromkeys(
        (".html", ".htm", ".xml", ".plist", ".xsd", ".entitlements", ".xcprivacy"),
        markup,
    ),
    **dict.fromkeys((".vue", ".svelte", ".astro"), component),
    **dict.fromkeys((".ini", ".cfg"), INI),
    **dict.fromkeys(
        (".service", ".timer", ".socket", ".target", ".mount", ".path"), INI
    ),
    ".properties": PROPERTIES,
    ".desktop": INI,
    ".iss": INNO,
    ".scm": SCHEME,
    **dict.fromkeys((".xcstrings", ".storekit"), JSON),
    ".prisma": PRISMA,
    **dict.fromkeys((".graphql", ".gql", ".graphqls"), GRAPHQL),
    **dict.fromkeys((".tf", ".tfvars", ".hcl"), HCL),
    **dict.fromkeys((".rb", ".rake", ".gemspec", ".podspec", ".ru"), RUBY),
    ".php": PHP,
    **dict.fromkeys((".lua", ".luau"), LUA),
    **dict.fromkeys((".ps1", ".psm1", ".psd1"), POWERSHELL),
    **dict.fromkeys((".mmd", ".mermaid"), mermaid),
}
PIP_PREFIXES = (
    "dev",
    "test",
    "tests",
    "docs",
    "doc",
    "prod",
    "ci",
    "lint",
    "build",
    "local",
    "base",
    "extra",
    "optional",
)
RUBY_NAMES = (
    "Gemfile",
    "Rakefile",
    "Brewfile",
    "Podfile",
    "Fastfile",
    "Appfile",
    "Matchfile",
    "Dangerfile",
    "Guardfile",
    "Vagrantfile",
)
HASH_LINE_NAMES = (
    ".gitignore",
    ".gitattributes",
    ".dockerignore",
    ".prettierignore",
    ".eslintignore",
    ".npmignore",
    ".vercelignore",
    "CODEOWNERS",
    ".nvmrc",
    ".node-version",
    ".python-version",
    ".ruby-version",
    ".tool-versions",
)
NAMES = [
    *(
        (name, shell)
        for name in (
            "Dockerfile*",
            "Containerfile*",
            "*.dockerfile",
            "*.Dockerfile",
            ".env*",
        )
    ),
    *((name, RUBY) for name in RUBY_NAMES),
    *((name, shell) for name in ("Makefile", "makefile", "GNUmakefile")),
    *(
        (name, shell)
        for name in (
            "requirements*.txt",
            *(
                prefix + separator + "requirements.txt"
                for prefix in PIP_PREFIXES
                for separator in "-_"
            ),
            "requirements*.in",
            "*-requirements.in",
            "*_requirements.in",
            "constraints*.txt",
            "*-constraints.txt",
            "env.example",
            "env.sample",
            "*.env.example",
        )
    ),
    *((name, GO) for name in ("go.mod", "go.work")),
    ("Package.resolved", JSON),
    *((name, INI) for name in (".editorconfig", ".npmrc", ".gitmodules")),
    *((name, HASH_LINES) for name in HASH_LINE_NAMES),
]
UNKNOWN = (
    ": No comment parser for this file type. Add one to tools/check-source-comments.py, "
    "or ask the user to list the file in quality.source_comments.exclude in PROJECT.json."
)


PATHS = [
    (".kamal/secrets*", shell),
    ("requirements/*.txt", shell),
    ("requirements/*.in", shell),
]


def by_path(name):
    for pattern, reader in PATHS:
        if fnmatchcase(name, pattern) or fnmatchcase(name, "*/" + pattern):
            return reader
    return None


def language(name):
    path = PurePosixPath(name)
    if by_path(name):
        return by_path(name)
    for pattern, reader in NAMES:
        if fnmatchcase(path.name, pattern):
            return reader
    return LANGUAGES.get(path.suffix.lower())


def exempt(name, exclude):
    path = PurePosixPath(name)
    if any(fnmatchcase(name, pattern) for pattern in exclude):
        return True
    if by_path(name) or any(fnmatchcase(path.name, pattern) for pattern, _ in NAMES):
        return False
    return path.suffix.lower() in DOCUMENTS | GENERATED or any(
        fnmatchcase(path.name, pattern) for pattern in DOCUMENT_NAMES
    )


def interpreter(text):
    first = text.split("\n", 1)[0]
    if not first.startswith("#!"):
        return None
    words = first[2:].split()
    if words and PurePosixPath(words[0]).name == "env":
        rest, words = words[1:], []
        while rest:
            word = rest.pop(0)
            if word in ("-u", "-C", "--unset", "--chdir") and rest:
                rest.pop(0)
            elif not word.startswith("-") and "=" not in word:
                words.append(word)
    name = re.sub(r"[\d.]+$", "", PurePosixPath(words[0]).name) if words else ""
    return INTERPRETERS.get(name)


def language_for(name, text):
    reader = language(name)
    if reader is None and not PurePosixPath(name).suffix:
        return interpreter(text)
    return reader


def comments(name, text, directives=()):
    reader = language_for(name, text)
    if reader is None:
        raise ValueError(name + UNKNOWN)
    return [
        (line, comment)
        for line, comment in reader(text)
        if not (line == 1 and comment.startswith("#!"))
        and not any(re.fullmatch(pattern, comment) for pattern in directives)
    ]


def source_rules(project):
    return (project.get("quality") or {}).get("source_comments")


def load_exceptions(root):
    main = trusted.trusted_project(root)
    defined = main is not None and "source_comments" in (main.get("quality") or {})
    rules = source_rules(main if defined else trusted.local_project(root)) or {}
    return rules.get("directives") or [], rules.get("exclude") or []


def links(root):
    changed = set(trusted.paths(root, "--modified"))
    staged = (entry.partition("\t") for entry in trusted.paths(root, "--stage"))
    return {
        name
        for mode, _, name in staged
        if mode.startswith("120000 ") and name not in changed
    }


def authored(root):
    names = trusted.paths(root, "-co", "--exclude-standard")
    linked = links(root)
    return sorted(
        name
        for name in names
        if name not in linked
        and Path(root, name).is_file()
        and not Path(root, name).is_symlink()
    )


def check(root):
    directives, exclude = load_exceptions(root)
    errors = []
    for name in authored(root):
        if exempt(name, exclude):
            continue
        if language(name) is None and PurePosixPath(name).suffix:
            errors.append(name + UNKNOWN)
            continue
        try:
            text = Path(root, name).read_text(encoding="utf-8-sig")
            found = comments(name, text, directives)
        except (UnicodeDecodeError, SyntaxError, tokenize.TokenError) as error:
            errors.append(name + ": Cannot parse the file: " + str(error))
            continue
        except ValueError as error:
            errors.append(str(error))
            continue
        errors.extend(
            name + ":" + str(line) + ": " + comment.splitlines()[0]
            for line, comment in found
        )
    return errors


def main():
    errors = check(ROOT)
    for error in errors:
        print(error, file=sys.stderr)
    if errors:
        print(
            "Remove each comment. Explain with names, types, tests, or docs.",
            file=sys.stderr,
        )
    return bool(errors)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        print("Source check failed: " + str(error), file=sys.stderr)
        sys.exit(1)
