from __future__ import annotations

from ..jobs import make_job
from .base import Board, collect, fetch_xml, read_page


class Personio(Board):
    name, label = "personio", "Personio"
    needs_reading = True        # only for the employers whose feed leaves the text out
    links = (r"(?P<slug>[\w-]+)\.jobs\.personio\.(?:com|de)",)

    def find_at(self, entry, ctx):
        slug = entry["slug"]

        def make(p):
            parts = [f"{d.findtext('name') or ''}\n{d.findtext('value') or ''}" for d in p.iter("jobDescription")]
            return make_job(self.name, slug, p.findtext("id"), p.findtext("name"), p.findtext("subcompany") or entry.get("company") or slug,
                            p.findtext("office"), p.findtext("createdAt"), f"https://{slug}.jobs.personio.com/job/{p.findtext('id')}",
                            "\n".join(parts),
                            type=" ".join(x for x in (p.findtext("employmentType"), p.findtext("schedule")) if x),
                            extra_loc=[o.text or "" for o in p.findall("additionalOffices/office")])
        return collect(ctx, entry.get("company") or slug, fetch_xml(ctx, f"https://{slug}.jobs.personio.com/xml").iter("position"), make)

    def read(self, job, ctx):
        return read_page(job, ctx, self.label)
