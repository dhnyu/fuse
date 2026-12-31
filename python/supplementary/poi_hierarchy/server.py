"""Read-only, loopback-only POI hierarchy explorer."""

import json
import sqlite3
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import pandas as pd
from taxonomy import base, data


def records(name):
    return json.loads(
        pd.read_csv(base / f"{name}.csv", keep_default_na=False).to_json(orient="records")
    )


cases = records("map")
catalog = json.dumps(
    {
        "tree": records("nodes"),
        "freq": records("frequency"),
        "docs": json.loads((base / "docs.json").read_text()),
        "cases": [dict(id=i, **c) for i, c in enumerate(cases)],
    },
    ensure_ascii=False,
).encode()
db = sqlite3.connect(f"file:{data}/main_data/korea_P.gpkg?mode=ro", uri=True)


def nearby(i):
    if not 0 <= i < len(cases):
        raise ValueError(i)
    a = cases[i]
    x = a["x"]
    y = a["y"]
    # The RTree's min and max bound each point with outward rounding.
    rows = db.execute(
        """SELECT (minx+maxx)/2-?,(miny+maxy)/2-?,POI_NM,NF_ID,POI_CL_DC
 FROM rtree_points_geom r JOIN points p ON p.fid=r.id
 WHERE minx<=? AND maxx>=? AND miny<=? AND maxy>=?""",
        (x, y, x + 250, x - 250, y + 250, y - 250),
    ).fetchall()
    assert a["NF_ID"] in {r[3] for r in rows}
    return json.dumps(rows, ensure_ascii=False).encode()


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = urlsplit(self.path).path
        mime = "application/json"
        if path == "/":
            body = Path(__file__).with_name("index.html").read_bytes()
            mime = "text/html"
        elif path == "/catalog":
            body = catalog
        elif path.startswith("/near/") and path[6:].isdigit() and int(path[6:]) < len(cases):
            body = nearby(int(path[6:]))
        elif path in ("/classification.csv", "/frequency.csv", "/nodes.csv", "/depth.csv", "/cost.csv"):
            body = (base / path[1:]).read_bytes()
            mime = "text/csv"
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    HTTPServer(("127.0.0.1", 8954), Handler).serve_forever()
