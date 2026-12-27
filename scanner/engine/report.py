"""What each source returned and what went wrong in one run. The digest shows it and the log keeps it."""
from __future__ import annotations


class Report:
    def __init__(self):
        self.problems = []      # plain-words lines, shown at the top of the digest
        self.codes = []         # the same problems as short fixed codes with nothing personal in them, for bug reports
        self.sources = {}       # name -> {"received", "unusable"}
        self.searches = []      # one dict per search, for the log
        self.not_read = {}      # (source, reason) -> how many postings could not be opened
        self.incomplete = set()     # sources that could not be read to the end. The next scan looks further back there

    def problem(self, line, code):
        if line not in self.problems:
            self.problems.append(line)
            self.codes.append(code)

    def received(self, source, n=1, unusable=0):
        row = self.sources.setdefault(source, {"received": 0, "unusable": 0})
        row["received"] += n
        row["unusable"] += unusable

    def could_not_read(self, source, reason):
        self.not_read[(source, reason)] = self.not_read.get((source, reason), 0) + 1

    def finish(self):
        """Turn the counts into problem lines, once the run is over."""
        for (source, reason), n in self.not_read.items():
            one = n == 1
            self.problem(f"{source}: {n} full posting{'' if one else 's'} could not be read ({reason}). "
                         f"{'It is' if one else 'They are'} listed under 'could not check', not rejected.",
                         f"{source} posting unreadable x{n}: {reason}")
        for name, row in self.sources.items():
            if row["unusable"]:
                self.problem(f"{name}: {row['unusable']} of {row['received']} records could not be used. "
                             "If this keeps happening, the site may have changed.", f"records unusable {row['unusable']}/{row['received']}")
