# Copyright 2026 Duatic AG
#
# Redistribution and use in source and binary forms, with or without modification, are permitted provided that
# the following conditions are met:
#
# 1. Redistributions of source code must retain the above copyright notice, this list of conditions, and
#    the following disclaimer.
#
# 2. Redistributions in binary form must reproduce the above copyright notice, this list of conditions, and
#    the following disclaimer in the documentation and/or other materials provided with the distribution.
#
# 3. Neither the name of the copyright holder nor the names of its contributors may be used to endorse or
#    promote products derived from this software without specific prior written permission.
#
# THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND ANY EXPRESS OR IMPLIED
# WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A
# PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE FOR
# ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED
# TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION)
# HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING
# NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
# POSSIBILITY OF SUCH DAMAGE.

"""The body below the root tag: blank lines, comments and macro calls."""

from __future__ import annotations

import re
import textwrap

from duatic_xacro_hooks.common import is_macro_call, parse_nolint
from duatic_xacro_hooks.formatting.layout import (
    EOL_MARKER,
    collapse_empty,
    indent_of,
    root_start,
    split_eol,
)
from duatic_xacro_hooks.formatting.tags import format_tag


def mark_eol_comments(src: str) -> str:
    """Tag the comments behind other content on their line.

    Re-indenting would put them on their own line. Comments directly in front of an element on that
    line are not tagged: they belong to it.

    :param src: content of the file
    :type src: str
    :returns: the text with the marked comments
    :rtype: str
    """
    start = root_start(src)

    def repl(m: re.Match[str]) -> str:
        """Mark a comment that follows other content on its line (not above the root tag).

        :param m: match of a comment or other token
        :type m: re.Match[str]
        :returns: the replacement text
        :rtype: str
        """
        if m.group(1) or m.start() < start:
            return m.group(0)
        line_start = src.rfind("\n", 0, m.start()) + 1
        if not src[line_start : m.start()].strip():
            return m.group(0)

        # a comment right in front of an element on the same line belongs to that element
        line_end = src.find("\n", m.end())
        after = src[m.end() : line_end if line_end >= 0 else len(src)].lstrip()
        if re.match(r"<[\w:.-]", after):
            return m.group(0)
        return f"<!--{EOL_MARKER}{m.group(2)}-->"

    return re.sub(r"(<!\[CDATA\[.*?\]\]>)|<!--(.*?)-->", repl, src, flags=re.S)


def place_eol_comments(lines: list[str]) -> None:
    """Place the comments that were at a line end.

    All `nolint` comments of a line are merged into one that goes back to the end of the line they
    followed, any other comment moves above that line (below it for a closing tag).

    Examples::

        >>> marker = "<!--" + EOL_MARKER
        >>> lines = ["<a/>", f"{marker} nolint: x -->", f"{marker} note -->", f"{marker} nolint: b -->"]
        >>> place_eol_comments(lines)
        >>> lines
        ['<!-- note -->', '<a/>  <!-- nolint: b, x -->']

    :param lines: lines of the formatted text, changed in place
    :type lines: list[str]
    """
    marker = "<!--" + EOL_MARKER

    # the marked comments that directly follow each other were all behind the same line
    chains: list[list[tuple[int, int]]] = []
    for s, e in comment_ranges(lines):
        if not lines[s].lstrip().startswith(marker):
            continue
        if chains and chains[-1][-1][1] + 1 == s:
            chains[-1].append((s, e))
        else:
            chains.append([(s, e)])

    for chain in reversed(chains):
        first, last = chain[0][0], chain[-1][1]
        blocks = []  # (is a nolint, its codes, lines) of each comment
        for s, e in chain:
            block = [lines[s + i].replace(marker, "<!--", 1) if i == 0 else lines[s + i] for i in range(e - s + 1)]
            is_nolint, codes = parse_nolint(block[0].strip()[4:-3]) if s == e else (False, frozenset())
            blocks.append((is_nolint, codes, block))

        # comments that follow another comment (or the start) stay put
        prev = first - 1
        if prev < 0 or lines[prev].lstrip().startswith("<!--"):
            lines[first : last + 1] = [ln for _, _, block in blocks for ln in block]
            continue

        # all nolints become one at the end of the line above (none of them with codes: all checks)
        nolints = [codes for is_nolint, codes, _ in blocks if is_nolint]
        others = [block for is_nolint, _, block in blocks if not is_nolint]
        code, existing = split_eol(lines[prev])
        if existing:
            nolints.append(parse_nolint(existing[4:-3])[1])
        if nolints:
            merged = frozenset() if any(not codes for codes in nolints) else frozenset().union(*nolints)
            text = "<!-- nolint" + (f": {', '.join(sorted(merged))}" if merged else "") + " -->"
            lines[prev] = code.rstrip() + "  " + text

        # any other comment moves above the line it followed, or stays below a closing tag
        flat = [ln for block in others for ln in block]
        if code.lstrip().startswith("</"):
            lines[first : last + 1] = flat
            continue
        pad = lines[prev][: indent_of(lines[prev])]
        if flat:
            flat[0] = pad + flat[0].lstrip()
            for block in others[1:]:
                flat[flat.index(block[0])] = pad + block[0].lstrip()
        del lines[first : last + 1]
        lines[prev:prev] = flat


def collapse_comment_only(lines: list[str]) -> None:
    """Close elements without a body on the line of their opening tag.

    This also applies to elements with only comments in them, which move above the tag.

    Examples::

        >>> lines = ["<r>", "  <a>", "    <!-- x -->", "  </a>", "</r>"]
        >>> collapse_comment_only(lines)
        >>> lines
        ['<r>', '  <!-- x -->', '  <a/>', '</r>']

    :param lines: lines of the body, one element per line, changed in place
    :type lines: list[str]
    """
    changed = True
    while changed:
        changed = False
        ranges = dict(comment_ranges(lines))
        for i, line in enumerate(lines):
            code, eol = split_eol(line)
            name = OPEN_TAG_NAME_RE.match(code.strip())
            if i == 0 or not name or not opens_scope(line) or "xml:space" in code:
                continue

            # only comments (and blank lines) up to the closing tag
            j = i + 1
            while j < len(lines) and (not lines[j].strip() or j in ranges):
                j = ranges[j] + 1 if j in ranges else j + 1
            closing, closing_eol = split_eol(lines[j]) if j < len(lines) else ("", "")
            if closing.strip() != f"</{name.group(1)}>":
                continue

            pad = lines[i][: indent_of(lines[i])]
            block: list[str] = []
            k = i + 1
            while k < j:
                end = ranges.get(k, k)  # blank lines between comments are dropped, those in them kept
                if lines[k].strip():
                    block.extend([pad + lines[k].lstrip(), *lines[k + 1 : end + 1]])
                k = end + 1
            # a `nolint` behind either tag ends up behind the collapsed one
            nolint = "  " + (eol or closing_eol).strip() if eol or closing_eol else ""
            lines[i : j + 1] = block + [code.rstrip()[:-1] + "/>" + nolint]
            changed = True
            break


def comment_ranges(lines: list[str]) -> list[tuple[int, int]]:
    """(first line, last line) of every comment; single-line comments have first == last.

    Examples::

        >>> comment_ranges(["<a/>", "<!-- one -->", "<!--", "two", "-->"])
        [(1, 1), (2, 4)]

    :param lines: lines of the text
    :type lines: list[str]
    :returns: the (first line, last line) pairs
    :rtype: list[tuple[int, int]]
    """
    ranges = []
    i = 0
    while i < len(lines):
        stripped = lines[i].lstrip()
        if stripped.startswith("<!--"):
            j = i
            if "-->" not in stripped[4:]:
                j += 1
                while j < len(lines) - 1 and "-->" not in lines[j]:
                    j += 1
            ranges.append((i, j))
            i = j + 1
        else:
            i += 1
    return ranges


def comment_block_start(lines: list[str], idx: int) -> int:
    """Find the comment block right above idx.

    If the line(s) right above idx are comments, return the first line of that comment block.
    A block is a run of directly subsequent comments (single- or multi-line).

    Examples::

        >>> comment_block_start(["<a/>", "<!-- x -->", "<!-- y -->", "<b/>"], 3)
        1

    :param lines: lines of the text
    :type lines: list[str]
    :param idx: index of the line below the comments
    :type idx: int
    :returns: the index of the first comment line, or `idx`
    :rtype: int
    """
    end_to_start = {e: s for s, e in comment_ranges(lines)}
    while idx - 1 in end_to_start:
        idx = end_to_start[idx - 1]
    return idx


def reformat_comments(lines: list[str], size: int, max_len: int) -> None:
    """Format the comments.

    Short single-line comments are kept. Every other comment (multi-line, or too long for
    max_len) becomes a block: `<!--` and `-->` on their own lines (aligned), the text at the
    same indentation, wrapped to max_len. Relative indentation of the text lines is
    kept, lines are never joined. Tabs are expanded, trailing whitespace is removed.

    :param lines: lines of the text, changed in place
    :type lines: list[str]
    :param size: columns per indentation level
    :type size: int
    :param max_len: maximum line length
    :type max_len: int
    """
    for s, e in reversed(comment_ranges(lines)):
        first = lines[s].rstrip()
        col = indent_of(first)
        pad = " " * col

        # single-line comment: keep it if it fits, else wrap it
        if s == e:
            inner = first.strip()[4:-3].strip()
            if not inner or len(f"{pad}<!-- {inner} -->") <= max_len:
                lines[s] = f"{pad}<!-- {inner} -->" if inner else first
                continue
            texts = [(0, inner)]

        # multi-line comment: (relative indent, text) per line
        else:
            raw = [ln.expandtabs(size).rstrip() for ln in lines[s : e + 1]]
            head = raw[0].strip()[4:].strip()
            tail = raw[-1].strip()[:-3].strip() if raw[-1].strip().endswith("-->") else ""
            middle = raw[1:-1] + ([raw[-1].rstrip()[:-3].rstrip()] if tail else [])
            filled = [ln for ln in middle if ln.strip()]
            base = min((indent_of(ln) for ln in filled), default=0)
            texts = [(0, head)] if head else []
            texts += [(indent_of(ln) - base, ln.strip()) if ln.strip() else (0, "") for ln in middle]

            # a trailing blank line before `-->` / leading blank after `<!--` carries no text
            while texts and not texts[0][1] and not head:
                texts.pop(0)
            while texts and not texts[-1][1]:
                texts.pop()

        # rebuild as a block with `<!--` and `-->` on their own lines
        out = [f"{pad}<!--"]
        for rel, text in texts:
            if not text:
                out.append("")
                continue
            text_pad = " " * (col + rel)
            width = max(max_len - len(text_pad), 1)
            for part in textwrap.wrap(text, width=width, break_long_words=False, break_on_hyphens=False) or [""]:
                out.append(text_pad + part)
        out.append(f"{pad}-->")
        lines[s : e + 1] = out


def macro_call_name(line: str) -> str | None:
    """Name of the macro called on this line (opening or self-closing tag), if any.

    Examples::

        >>> macro_call_name('  <xacro:wheel a="1"/>')
        'wheel'
        >>> macro_call_name('<xacro:if value="1">') is None  # a directive, not a macro
        True

    :param line: one line of the body
    :type line: str
    :returns: the macro name, or None
    :rtype: str | None
    """
    m = re.match(r"\s*<xacro:([\w.-]+)", line)
    return m.group(1) if m and is_macro_call(f"xacro:{m.group(1)}") else None


def ends_macro_call(line: str) -> str | None:
    """Macro name if this line completes a call: `<xacro:x .../>` or `</xacro:x>`.

    Examples::

        >>> ends_macro_call("</xacro:wheel>")
        'wheel'
        >>> ends_macro_call('<xacro:wheel a="1"/>')
        'wheel'
        >>> ends_macro_call('<xacro:wheel a="1">') is None  # still open
        True

    :param line: one line of the body
    :type line: str
    :returns: the macro name, or None
    :rtype: str | None
    """
    line = split_eol(line)[0]
    m = re.match(r"\s*</xacro:([\w.-]+)>$", line)
    if m and is_macro_call(f"xacro:{m.group(1)}"):
        return m.group(1)
    return macro_call_name(line) if line.rstrip().endswith("/>") else None


def is_macro_def_start(line: str) -> bool:
    """Whether the line opens an `xacro:macro` definition.

    :param line: one line of the body
    :type line: str
    :returns: True if it does
    :rtype: bool
    """
    return re.match(r"\s*<xacro:macro[\s>]", line) is not None


BLOCK_SCOPES = {"xacro:macro", "xacro:if", "xacro:unless"}  # the root's children are blocks too
PADDED_SCOPES = {"robot", "xacro:macro"}  # blank line behind the opening and above the closing tag
OPEN_TAG_NAME_RE = re.compile(r"<([\w:.-]+)")


def opens_scope(line: str) -> bool:
    """Whether the line opens an element that is closed on a later line.

    Examples::

        >>> opens_scope('<a x="1">'), opens_scope("<a/>"), opens_scope("<a>text</a>")
        (True, False, False)

    :param line: one line of the body
    :type line: str
    :returns: True if it does
    :rtype: bool
    """
    tag = split_eol(line)[0].strip()
    m = OPEN_TAG_NAME_RE.match(tag)
    if not m or tag.startswith(("<!--", "<?")) or tag.endswith("/>") or not tag.endswith(">"):
        return False
    return not tag.endswith(f"</{m.group(1)}>")


def preserved_end(lines: list[str], start: int) -> int:
    """Index of the line that closes the element opened on line `start` (the last line if it is never closed).

    Examples::

        >>> preserved_end(["<a>", "<a>", "</a>", "</a>", "<b/>"], 0)
        3

    :param lines: lines of the body
    :type lines: list[str]
    :param start: index of the line with the opening tag
    :type start: int
    :returns: the index of the closing line
    :rtype: int
    """
    name = re.escape(OPEN_TAG_NAME_RE.match(lines[start].lstrip()).group(1))  # type: ignore[union-attr]
    depth = 0
    for i in range(start, len(lines)):
        depth += len(re.findall(rf"<{name}(?=[\s>/])(?:[^<>]|<!\[CDATA\[.*?\]\]>)*(?<!/)>", lines[i]))
        depth -= len(re.findall(rf"</{name}\s*>", lines[i]))
        if depth <= 0:
            return i
    return len(lines) - 1


def block_spacing(lines: list[str], in_comment: set[int]) -> tuple[set[int], set[int], set[int]]:
    """Insert blank lines between blocks.

    Blank lines between the blocks of the scopes that hold blocks: the root, macro bodies and
    `xacro:if` / `unless` bodies. Every child element is a block and is separated from its
    neighbours by a blank line, except from a directly following block with the same tag name
    (macro definitions are always separated).
    Comments directly above a block belong to it: the blank line goes above them, and they
    separate it from an equal block above. The robot and macro bodies also have a blank line behind
    the opening and above the closing tag.

    :param lines: lines of the body, one element per line
    :type lines: list[str]
    :param in_comment: indexes of the comment lines
    :type in_comment: set[int]
    :returns: (lines that get a blank above, those where it is forced even right behind an opening
        tag, the child lines of these scopes)
    :rtype: tuple[set[int], set[int], set[int]]
    """
    above: set[int] = set()
    forced: set[int] = set()
    handled: set[int] = set()
    stack: list[tuple[int, str, list[int]]] = []  # (indent, tag, children) of the open elements

    def close(scope: tuple[int, str, list[int]], closing: int | None) -> None:
        """Add the blank lines of a scope whose closing tag is on line `closing`.

        :param scope: (indent, tag, child lines) of the scope
        :type scope: tuple[int, str, list[int]]
        :param closing: index of the line with its closing tag, if it has one
        :type closing: int | None
        """
        _, tag, kids = scope
        if tag not in BLOCK_SCOPES and tag != "robot":
            return
        handled.update(kids)
        names = [OPEN_TAG_NAME_RE.match(lines[k].lstrip()).group(1) for k in kids]  # type: ignore[union-attr]
        for n, kid in enumerate(kids):
            start = comment_block_start(lines, kid)
            if n == 0:
                if tag in PADDED_SCOPES:
                    above.add(start)
                    forced.add(start)
            elif names[n] != names[n - 1] or start != kid or names[n] == "xacro:macro":
                above.add(start)
        if tag in PADDED_SCOPES and kids and closing is not None:
            above.add(closing)
            forced.add(closing)

    opaque_end = -1  # last line of an `xml:space="preserve"` element: its lines are not structure
    for i, line in enumerate(lines):
        stripped = line.strip()
        if i <= opaque_end or i in in_comment or not stripped:
            continue
        col = indent_of(line)
        while stack and col <= stack[-1][0]:
            close(stack.pop(), i if stripped.startswith("</") else None)
        if stripped.startswith("</") or not OPEN_TAG_NAME_RE.match(stripped):
            continue
        if stack:
            stack[-1][2].append(i)
        if opens_scope(line) and 'xml:space="preserve"' in stripped:
            opaque_end = preserved_end(lines, i)
        elif i == 0 or opens_scope(line):
            tag = OPEN_TAG_NAME_RE.match(stripped).group(1)  # type: ignore[union-attr]
            stack.append((col, tag, []))
    while stack:
        close(stack.pop(), None)
    return above, forced, handled


def format_body(text: str, max_len: int, indent_size: int = 2, indent_type: str = "space") -> str:
    """Format everything below the root tag: blank lines, macro calls, comments and tag wrapping.

    :param text: XML text with one element per line, starting at the root tag
    :type text: str
    :param max_len: maximum line length
    :type max_len: int
    :param indent_size: columns per indentation level
    :type indent_size: int
    :param indent_type: `space` or `tab`
    :type indent_type: str
    :returns: the formatted text
    :rtype: str
    """
    lines = collapse_empty(text).splitlines()
    if not lines:
        return text

    place_eol_comments(lines)
    # comments inside text content stay inline: just drop the marker
    lines = [ln.replace("<!--" + EOL_MARKER, "<!--") for ln in lines]
    collapse_comment_only(lines)

    # lines are handled with space indentation, tabs come last
    reformat_comments(lines, indent_size, max_len)

    # columns of every comment line, and where each comment block starts
    ranges = comment_ranges(lines)
    comment_col = {}  # comment line -> columns of structural indentation
    for s, e in ranges:
        col = indent_of(lines[s])
        for i in range(s, e + 1):
            comment_col[i] = col
    block_starts = set()
    prev_end = -2
    for s, e in ranges:
        if s != prev_end + 1:
            block_starts.add(s)
        prev_end = e

    # where blank lines go: between the blocks of the root, macro and `xacro:if` / `unless` bodies,
    # above comment blocks, and above the macro calls and definitions outside of those
    blank_before, force_blank, handled = block_spacing(lines, set(comment_col))
    blank_before |= block_starts
    for i, line in enumerate(lines):
        if i in comment_col or i in handled:
            continue
        if macro_call_name(line) is not None or is_macro_def_start(line):
            # keep a leading comment block attached to the tag it documents
            start = comment_block_start(lines, i)
            if start == i and i > 0 and macro_call_name(line):
                # subsequent calls of the same macro stay together
                prev = lines[i - 1]
                same_indent = indent_of(prev) == indent_of(line)
                if same_indent and ends_macro_call(prev) == macro_call_name(line):
                    continue
            blank_before.add(start)
            if is_macro_def_start(line):
                force_blank.add(start)

    # emit the lines with their blank lines, wrapping tags
    out: list[tuple[str, int]] = []  # (text, columns of structural indentation)
    after_container = False  # last emitted line opens a parent tag (maybe wrapped)

    def add_blank(force: bool = False) -> None:
        """Add a blank line unless the last one is blank or opens a parent tag.

        :param force: also add it right behind an opening parent tag
        :type force: bool
        """
        if out and out[-1][0].strip() and (force or not after_container):
            out.append(("", 0))

    for i, line in enumerate(lines):
        # a blank line above this line, and none are kept from the source
        if i in blank_before:
            add_blank(force=i in force_blank)
        if not line.strip():
            if out and out[-1][0].strip():
                out.append(("", 0))
            continue
        if i in comment_col:
            out.append((line, comment_col[i]))
            after_container = False
            continue

        cols = indent_of(line)
        out.extend((ln, cols) for ln in format_tag(line, max_len))
        tag = split_eol(line)[0].strip()
        after_container = (  # an opening tag that has children, e.g. `<robot ...>`
            tag.startswith("<")
            and not tag.startswith(("</", "<!--", "<?"))
            and tag.endswith(">")
            and not tag.endswith("/>")
        )

    while out and not out[-1][0].strip():
        out.pop()

    # tabs replace the structural indentation only
    result = []
    for text, cols in out:
        if indent_type == "tab":
            lead = min(cols, len(text) - len(text.lstrip(" "))) // indent_size * indent_size
            text = "\t" * (lead // indent_size) + text[lead:]
        result.append(text)
    return "\n".join(result) + "\n"
