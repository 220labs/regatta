"""How many words of a Markdown text a reader reads: crew-report's and the owner's time's one count (a live hook loads it, so it is small)."""
import re

LINK_RE = re.compile(r"!?\[([^\]]*)\]\([^)]*\)|\[([^\]]*)\]\[[^\]]*\]")
URL_RE = re.compile(r"<?(?:https?|file|mailto):[^\s>)]*>?|<[^>]+>")


def tokens(s):
    return sum(1 for t in s.split() if re.search(r"[^\W_]", t))


def md_words(text):
    """Weighted words of a Markdown file: prose 1.0, fenced code and table rows 0.5; link text kept,
    URLs, tags and markup characters dropped."""
    text = re.sub(r"<!--.*?-->", " ", text, flags=re.S)
    total, fence = 0.0, None
    for line in text.splitlines():
        s = line.strip()
        m = re.match(r"(`{3,}|~{3,})", s)
        if m:
            if fence is None:
                fence = m.group(1)[0]
            elif m.group(1)[0] == fence:
                fence = None
            continue
        if fence:
            total += 0.5 * tokens(s)
            continue
        s = LINK_RE.sub(lambda g: " " + (g.group(1) or g.group(2) or "") + " ", s)
        s = URL_RE.sub(" ", s)
        s = re.sub(r"^(?:>\s*)*(?:[-*+]|\d+[.)])\s+", "", s)
        s = re.sub(r"[`*_#>|~=\\]", " ", s)
        total += (0.5 if line.lstrip().startswith("|") else 1.0) * tokens(s)
    return total
