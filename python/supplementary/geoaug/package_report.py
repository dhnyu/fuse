from bank import T
import zipfile

with zipfile.ZipFile(
    T / "report_bundle.zip", "w", compression=zipfile.ZIP_DEFLATED
) as z:
    for p in sorted(T.rglob("*")):
        if p.is_file() and p.suffix in [
            ".md",
            ".csv",
            ".html",
            ".png",
            ".jpg",
            ".json",
        ]:
            z.write(p, p.relative_to(T))
