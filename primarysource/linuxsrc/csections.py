"""Cut a C source or header into addressable sections, without a compiler.

A section is a span of whole lines with a stable id:

- a function definition or declaration: its name (`synthvid_send_situ`);
- `struct x`, `union x`, `enum x` (an unnamed one is `enum_L<line>`) and `typedef x`;
- a variable with an initialiser, such as a table: its name;
- a `#define`: the macro's name; two or more `#define`s on consecutive lines are also a block,
  `block_<first macro>`, that holds them;
- `head`: everything above the first of these (the licence line, the includes, the opening comment).

The comment directly above an item (no blank line between) belongs to it.

A name used twice is `name.2`, `name.3`. The bare name goes to the definition: a function with a body, a variable
with an initialiser, a macro call that defines one. Prototypes and tentative variables are numbered after every
definition of the name, each group in file order, so `§name` reads the code however many times it was declared first.
Two definitions (the arms of a conditional) keep their file order.

The kernel's annotation macros (`__read_mostly`, `__initconst`, `__releases(x)`; the list is `_ANNOTATIONS`) are
dropped before a name is taken. The list is explicit because `__` also starts real names (`__i8042_command`).

The scan is a brace counter over the text with comments and string literals blanked, so it needs the file to be
balanced; at a preprocessor `#else` or `#elif` the depth and the count of open parentheses return to where the
`#if` was, so the two arms of a conditional do not both count. A `;` inside an open parenthesis does not end
a statement, so the body of a macro call such as a tracepoint definition yields no variables of its own. A file it
cannot balance is still cut, and carries a warning. Nothing here runs or
expands the preprocessor, so an item hidden behind a macro that looks like a type or a name is named by what the
text shows.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

KINDS = ("head", "function", "declaration", "struct", "union", "enum", "typedef", "variable", "define", "block")


@dataclass(frozen=True, slots=True)
class CSection:
    """One section: `first` and `last` are 1-based, inclusive file lines; `parent` is the block holding it."""

    id: str
    kind: str
    title: str
    first: int
    last: int
    parent: str = ""

    def to_json(self) -> list[object]:
        return [self.id, self.kind, self.title, self.first, self.last, self.parent]

    @staticmethod
    def from_json(row: list[object]) -> CSection:
        return CSection(str(row[0]), str(row[1]), str(row[2]), int(str(row[3])), int(str(row[4])), str(row[5]))


@dataclass(frozen=True, slots=True)
class Cut:
    sections: tuple[CSection, ...]
    warnings: tuple[str, ...] = ()


def mask(text: str) -> str:
    """`text` with the inside of comments, string literals and character literals replaced by spaces. Newlines, the
    quotes and every other character stay where they were, so a position in the result is a position in `text`."""

    def blank(piece: str) -> str:
        return "".join(ch if ch == "\n" else " " for ch in piece)

    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        pair = text[i : i + 2]
        if pair == "/*":
            end = text.find("*/", i + 2)
            end = n if end < 0 else end + 2
            out.append(blank(text[i:end]))
            i = end
        elif pair == "//":
            end = i
            while end < n and text[end] != "\n":
                end += 2 if text[end] == "\\" and end + 1 < n and text[end + 1] == "\n" else 1
            out.append(blank(text[i:end]))
            i = end
        elif c in "\"'":
            end = i + 1
            while end < n and text[end] != c and text[end] != "\n":
                end += 2 if text[end] == "\\" else 1
            end = min(end, n)
            out.append(c + blank(text[i + 1 : end]))
            if end < n and text[end] == c:
                out.append(c)
                end += 1
            i = end
        else:
            out.append(c)
            i += 1
    return "".join(out)


_AGGREGATE = re.compile(r"\b(struct|union|enum)\b\s*(\w+)?\s*$")
_DEFINE = re.compile(r"#\s*define\s+([A-Za-z_]\w*)")
_DIRECTIVE = re.compile(r"#\s*(\w+)")
_ANNOTATIONS = """
__acquires __aligned __alloc_size __always_inline __always_unused __bitwise __cacheline_aligned
____cacheline_aligned __cacheline_aligned_in_smp ____cacheline_aligned_in_smp
____cacheline_internodealigned_in_smp __cleanup __cold __const __counted_by __cpuidle __deprecated __exit
__exit_p __exitconst __exitdata __force __format_arg __free __guarded_by __init __initconst __initdata
__initdata_memblock __initdata_or_module __iomem __latent_entropy __malloc __maybe_unused __must_check
__must_hold __noclone __noinline __nonstring __noreturn __packed __percpu __pmem __printf __pt_guarded_by
__pure __randomize_layout __rcu __read_mostly __ref __refconst __refdata __releases __ro_after_init __scanf
__section __used __user __visible __weak
"""
_ATTRIBUTE = re.compile(
    r"__attribute__\s*\(\(.*?\)\)|\b(?:" + "|".join(_ANNOTATIONS.split()) + r")\b(?:\s*\((?:[^()]|\([^()]*\))*\))?"
)
_MACRO_NAME = re.compile(r"[A-Z][A-Z0-9_]*")
_POINTER = re.compile(r"\(\s*\*\s*(\w+)\s*\)")
_KEYWORDS = frozenset({"if", "for", "while", "switch", "return", "sizeof"})


def _group_start(header: str) -> int:
    """The index of the `(` that opens the last parenthesised group of `header`, or -1."""
    end = header.rfind(")")
    depth = 0
    for position in range(end, -1, -1):
        if header[position] == ")":
            depth += 1
        elif header[position] == "(":
            depth -= 1
            if depth == 0:
                return position
    return -1


def _group_name(header: str) -> tuple[str | None, int]:
    """The identifier in front of the last parenthesised group (`static int __init foo(void) __must_check` ->
    `foo`) and how many words precede the group; (None, 0) when there is no group."""
    start = _group_start(header)
    if start < 0:
        return None, 0
    before = header[:start].rstrip()
    found = re.search(r"(\w+)$", before)
    return (found.group(1) if found else None), len(re.findall(r"[\w*]+", before))


def _declarator(header: str) -> str | None:
    """The name a plain declaration declares: the identifier before `=` or the end, without array brackets."""
    head = re.sub(r"\[[^\]]*\]", " ", header.split("=", 1)[0]).strip()
    pointer = _POINTER.search(head)
    if pointer:
        return pointer.group(1)
    found = re.search(r"(\w+)\s*$", head)
    return found.group(1) if found else None


@dataclass(slots=True)
class _Item:
    kind: str  # function, struct, union, enum or variable
    name: str
    first: int
    typedef: bool = False


class _Scan:
    def __init__(self, text: str) -> None:
        self.lines = text.split("\n")
        if self.lines and self.lines[-1] == "":
            self.lines.pop()
        self.masked = mask(text).split("\n")
        self.found: list[tuple[str, str, str, int, int]] = []  # id, kind, title, first, last
        self.tentative: set[tuple[str, int]] = set()  # (name, first) of a variable declared without an initialiser
        self.runs: list[list[tuple[str, int, int]]] = []
        self.warnings: list[str] = []
        self._run: list[tuple[str, int, int]] = []

    def title_of(self, number: int) -> str:
        for line_no in range(number, len(self.lines) + 1):
            if self.masked[line_no - 1].strip():
                return " ".join(self.lines[line_no - 1].split())[:160]
        return ""

    def with_comment(self, first: int) -> int:
        """`first` moved up over the comment lines that touch it."""
        while first > 1 and self.masked[first - 2].strip() == "" and self.lines[first - 2].strip() != "":
            first -= 1
        return first

    def add(self, kind: str, name: str, first: int, last: int, comment: bool = True, tentative: bool = False) -> None:
        start = self.with_comment(first) if comment else first
        if tentative:
            self.tentative.add((name, start))
        self.found.append((name, kind, self.title_of(first), start, last))

    def flush_run(self) -> None:
        if len(self._run) >= 2:
            self.runs.append(list(self._run))
        self._run.clear()

    def define(self, name: str, first: int, last: int) -> None:
        if not (self._run and self._run[-1][2] + 1 == first):
            self.flush_run()
        self._run.append((name, first, last))
        self.add("define", name, first, last, comment=False)

    def statement(self, text: str, first: int, last: int) -> None:
        head = " ".join(_ATTRIBUTE.sub(" ", text).split())
        if not head or (head.startswith("extern ") and "(" not in head and "=" not in head):
            return
        if head.startswith("typedef"):
            # a function type (`typedef int name(args)`) is named before its group, a pointer to one inside `(*name)`
            called = _group_name(head)[0] if head.endswith(")") else None
            pointer = _POINTER.search(head)
            name = called or (pointer.group(1) if pointer else _declarator(head))
            if name:
                self.add("typedef", f"typedef {name}", first, last)
            return
        if re.fullmatch(r"(struct|union|enum)\s+\w+", head):
            return  # a forward declaration
        if "(" in head and "=" not in head.split("(", 1)[0]:
            name, words = _group_name(head)
            if name is None:  # `int (*name)(args);`: a variable that points to a function
                pointer = _POINTER.search(head)
                if pointer:
                    self.add("variable", pointer.group(1), first, last, tentative="=" not in head)
                return
            if name in _KEYWORDS:
                return
            if _MACRO_NAME.fullmatch(name):
                inner = re.match(r"\(\s*(\w+)", head[_group_start(head) :])
                if inner and words >= 2:
                    self.add("variable", inner.group(1), first, last)
            elif words >= 2:
                self.add("declaration", name, first, last)
            return
        name = _declarator(head)
        if name:
            self.add("variable", name, first, last, tentative="=" not in head)

    def open_item(self, text: str, number: int, first: int) -> _Item | None:
        head = " ".join(_ATTRIBUTE.sub(" ", text).split())
        if not head:
            return None
        typedef = head.startswith("typedef")
        aggregate = _AGGREGATE.search(head)
        if aggregate:
            return _Item(aggregate.group(1), aggregate.group(2) or "", first or number, typedef)
        if "=" in head and "(" not in head.split("=", 1)[0]:
            name = _declarator(head)
            return _Item("variable", name, first or number) if name else None
        if re.search(r"\)\s*[\w\s]*$", head):
            name, _ = _group_name(head)
            if name and name not in _KEYWORDS and not _MACRO_NAME.fullmatch(name):
                return _Item("function", name, first or number)
        return None

    def close_item(self, item: _Item, last: int, tail: str) -> None:
        declarator = _declarator(tail) or ""
        if item.kind in ("function", "variable"):
            self.add(item.kind, item.name, item.first, last)
            return
        if item.name:
            self.add(item.kind, f"{item.kind} {item.name}", item.first, last)
        if item.typedef and declarator:
            self.add("typedef", f"typedef {declarator}", item.first, last)
        elif not item.name and declarator:
            self.add("variable", declarator, item.first, last)
        elif not item.name:
            self.add(item.kind, f"{item.kind}_L{item.first}", item.first, last)

    def run(self) -> None:
        depth = 0
        extern_blocks = 0
        conditions: list[tuple[int, int]] = []  # depth and open parentheses where each `#if` was
        header: list[str] = []
        parens = 0  # parentheses open in `header`
        header_first = 0
        item: _Item | None = None
        tail: list[str] = []
        number = 0
        while number < len(self.lines):
            number += 1
            line = self.masked[number - 1]
            stripped = line.strip()
            if stripped.startswith("#"):
                end = number
                while self.lines[end - 1].rstrip().endswith("\\") and end < len(self.lines):
                    end += 1
                directive = _DIRECTIVE.match(stripped)
                word = directive.group(1) if directive else ""
                if word in ("if", "ifdef", "ifndef"):
                    conditions.append((depth, parens))
                elif word in ("else", "elif", "elifdef", "elifndef") and conditions:
                    depth, parens = conditions[-1]
                elif word == "endif" and conditions:
                    conditions.pop()
                elif word == "define" and depth == 0 and item is None:
                    macro = _DEFINE.match(stripped)
                    if macro:
                        self.define(macro.group(1), number, end)
                number = end
                continue
            if stripped:
                self.flush_run()
            for char in line:
                if char == "{":
                    if depth == 0 and item is None:
                        text = "".join(header)
                        if re.match(r'extern\s*"', text):
                            extern_blocks += 1
                            header, header_first, parens = [], 0, 0
                            continue
                        item = self.open_item(text, number, header_first)
                        header, header_first, parens = [], 0, 0
                        tail = []
                    depth += 1
                elif char == "}":
                    if depth == 0:
                        if extern_blocks:
                            extern_blocks -= 1
                        else:
                            self.warnings.append(f"line {number}: a closing brace with none open")
                        continue
                    depth -= 1
                    if depth == 0 and item is not None and item.kind == "function":
                        self.close_item(item, number, "")
                        item = None
                elif depth == 0 and item is not None:
                    if char == ";":
                        self.close_item(item, number, "".join(tail))
                        item, tail = None, []
                    else:
                        tail.append(char if not char.isspace() else " ")
                elif depth == 0:
                    # a `;` inside an open parenthesis (the arguments of a tracepoint macro) ends nothing
                    if char == ";" and parens <= 0:
                        self.statement("".join(header), header_first or number, number)
                        header, header_first, parens = [], 0, 0
                    elif char.isspace():
                        if header and header[-1] != " ":
                            header.append(" ")
                    else:
                        header_first = header_first or number
                        header.append(char)
                        parens += (char == "(") - (char == ")")
            # the end of a line separates words like any other white space: `int` and `name(` on two lines
            if header and header[-1] != " ":
                header.append(" ")
            tail.append(" ")
        self.flush_run()
        if depth != 0 or item is not None:
            self.warnings.append(f"the braces do not balance (depth {depth} at the end); later items may be missing")


def cut(text: str) -> Cut:
    """The sections of `text`, in file order (a block before the macros it holds)."""
    scan = _Scan(text)
    scan.run()
    entries: list[tuple[str, str, str, int, int, str]] = []  # base id, kind, title, first, last, block base id
    block_of: dict[int, str] = {}
    for run in scan.runs:
        block_of.update({first: f"block_{run[0][0]}" for _, first, _ in run})
    for name, kind, title, first, last in scan.found:
        entries.append((name, kind, title, first, last, block_of.get(first, "") if kind == "define" else ""))
    for run in scan.runs:
        entries.append(
            (f"block_{run[0][0]}", "block", f"{len(run)} defines from {run[0][0]}", run[0][1], run[-1][2], "")
        )
    entries.sort(key=lambda e: (e[3], 0 if e[1] == "block" else 1, -e[4]))

    seen: dict[str, int] = {}
    numbers: dict[int, int] = {}  # position in `entries` -> the n of `name.n`
    sections: list[CSection] = []
    first_line = entries[0][3] if entries else len(scan.lines) + 1
    if any(line.strip() for line in scan.lines[: first_line - 1]):
        sections.append(CSection("head", "head", "start of the file", 1, first_line - 1))
        seen["head"] = 1

    def declares_only(position: int) -> bool:
        base, kind, _, first, _, _ = entries[position]
        return kind == "declaration" or (kind == "variable" and (base, first) in scan.tentative)

    for position in sorted(range(len(entries)), key=declares_only):  # stable: definitions first, then file order
        base = entries[position][0]
        seen[base] = numbers[position] = seen.get(base, 0) + 1
    actual: dict[str, str] = {}
    for position, (base, kind, title, first, last, block) in enumerate(entries):
        count = numbers[position]
        ident = base if count == 1 else f"{base}.{count}"
        if kind == "block":
            actual[base] = ident
        sections.append(CSection(ident, kind, title, first, last, actual.get(block, block)))
    return Cut(tuple(sections), tuple(scan.warnings))
