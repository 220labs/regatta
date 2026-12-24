"""A seed's topic: the one pattern bin/pickup, bin/door.py, bin/blueprintlib.py, libexec/tidy, helm's sendlib
(through blueprintlib), keel's lookout and lighthouse's secrets_guard judge a topic by (the guard's door,
secrets_door.py, runs this file when a call has the door's shape). Each held its own copy of pickup's TOPIC_RE
until pickup's grew the backup suffixes and the copies still refused only `-raw` (logbook #3040): helm send could make a topic `pickup seeds` then
skipped by name alone. One file now, so they cannot drift again. Python 3.9, stdlib only.

What /finish and the rescue roads name a branch they keep a copy on: <branch>-raw (finish step 8), -prerebase,
-pre-reset / -local-pre-reset[-N] (autofinish-run's settle) and -stale-<head7> (a stale copy of another host's
put). A copy of a seed's tip passes every structural test for a seed (all its commits are `Seed:` ones, the brief
in its diff), so the name is the only thing that tells it apart: `seeds` skips such a name whatever else is there,
and TOPIC_RE refuses it as a topic, one pattern for both.
"""
import re

BACKUP_SUFFIX = r"-(?:raw|prerebase|pre-reset|local-pre-reset|stale-[0-9a-f]{7,40})(?:-\d+)?$"
BACKUP_NAME = re.compile(BACKUP_SUFFIX)
TOPIC_SHAPE = r"[a-z0-9][a-z0-9-]{2,39}"   # 3–40 characters of a-z, 0-9 and -
# The shape alone, backups not refused: door.py's parse reads it, so the door stays at least as wide as the fence
# guard's door (lighthouse's secrets_door.py) whatever that refuses (backup names too, since owed-edges), and a backup-named topic is refused by
# pickup inside the node, never on pickup's open road for an outside caller (the landing review, 2026-12-18).
SHAPE_RE = re.compile(r"^%s$" % TOPIC_SHAPE)
TOPIC_RE = re.compile(r"^(?!.*%s)%s$" % (BACKUP_SUFFIX, TOPIC_SHAPE))
