"""Read the site's search preference and the immutable revision it selects."""

from fastapi import HTTPException
from sqlalchemy import text


def search_preference(db, site):
    return db.execute(
        text("""SELECT pref.revision,pref.version,map.edges
                FROM archive_map_search pref
                LEFT JOIN archive_topology_revisions map
                    ON map.site_id=pref.site_id AND map.revision=pref.revision
                WHERE pref.site_id=:site"""),
        {"site": site},
    ).mappings().one_or_none()


def require_available(preference):
    if preference and preference["revision"] and preference["edges"] is None:
        raise HTTPException(
            409, "The selected search map is unavailable. Choose another revision or turn off map search in Camera map, then review the search again."
        )


def pinned_map(db, site, revision):
    if not revision:
        return None
    row = db.execute(
        text("""SELECT edges,layout FROM archive_topology_revisions
                WHERE site_id=:site AND revision=:revision"""),
        {"site": site, "revision": revision},
    ).mappings().one_or_none()
    if row is None:
        raise HTTPException(409, f"Recorded map revision {revision} is unavailable.")
    return row
