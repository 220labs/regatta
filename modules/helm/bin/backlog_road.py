"""Which board event put an answer into a backlog commit, and by which road (idea-start S23). The board's drain writes the
trailers, the Course reader judges them. A room's name is its viewer's word and proves no owner, so a yes needs the signed
road, whole: a commit that mixes roads, names none, or ties an item to no one event of its own grants nothing."""
import re

SIGNED, ROOM = "signed", "room"
# the backlog Course branch's own shape: only there does the reader judge a road
BRANCH = re.compile(r"claude/[\w.-]+/\d{4}-\d{2}-\d{2}-backlog")
# any line that only a board commit holds; read wider than it is written, so a damaged one is still no hand edit
MARK = re.compile(r"^[ \t]*(?:Board-(?:Event|Road|Item)\b|Taken-By:[ \t]*helm act\b)", re.M | re.I)


def trailers(own, ties):
    """The lines that name one commit's road, signed where OWN is set, and for each (item, event id) of TIES the event
    behind that item's box."""
    return "Board-Road: %s\n" % (SIGNED if own else ROOM) + "".join("Board-Item: %s %s\n" % tie for tie in ties)


def event(body, ident):
    """(the event that put IDENT's answer there, its road) by the commit BODY, or None where no whole record says so."""
    roads = re.findall(r"^Board-Road:[ \t]*(.*?)[ \t]*$", body, re.M)
    ties = [t.split() for t in re.findall(r"^Board-Item:(.*)$", body, re.M)]
    mine = [t[1] for t in ties if len(t) == 2 and t[0] == ident]
    if roads not in ([SIGNED], [ROOM]) or any(len(t) != 2 for t in ties) or len(mine) != 1 or [e for _, e in ties].count(mine[0]) != 1 \
            or re.findall(r"^Board-Event:[ \t]*(\S+)[ \t]*$", body, re.M).count(mine[0]) != 1:
        return None
    return mine[0], roads[0]


def signed(body, ident):
    """Whether commit BODY gives IDENT's answer by the signed road, the words that stood there already among them."""
    return (event(body, ident) or (None, None))[1] == SIGNED


def owners(keel, body, parents, ident):
    """Whether the answer that commit BODY put in IDENT's box is the owner's: keel's own word, and the signed road where
    the board wrote it."""
    if not keel.owners_commit(body, parents):
        return False
    return not MARK.search(body) or signed(body, ident)
