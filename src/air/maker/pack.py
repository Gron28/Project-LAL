"""The container of Office files: a zip archive of parts, with a list of what each part is and how the parts belong together."""
from __future__ import annotations

from datetime import datetime, UTC
import io
import posixpath
import zipfile

from ..canvas.svg import clean

HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
TYPES = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PACKAGE = "http://schemas.openxmlformats.org/package/2006"
OFFICE = "application/vnd.openxmlformats-officedocument."
CORE, APP = "docProps/core.xml", "docProps/app.xml"


class Pack:
    def __init__(self, main, kind, title="", language="en-US"):
        """`main` is the part that a program opens first, such as word/document.xml, and `kind` says what it is."""
        self.parts, self.kinds, self.links = {}, {}, {}
        self.main, self.kinds[main] = main, OFFICE + kind
        now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.link("", "officeDocument", main)
        self.link("", f"{PACKAGE}/relationships/metadata/core-properties", CORE)
        self.link("", "extended-properties", APP)
        self.put(CORE, f'<cp:coreProperties xmlns:cp="{PACKAGE}/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/" '
                       'xmlns:dcterms="http://purl.org/dc/terms/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
                       f"<dc:title>{clean(title)}</dc:title><dc:creator>LAL Air</dc:creator>"
                       f'<dcterms:created xsi:type="dcterms:W3CDTF">{now}</dcterms:created>'
                       f'<dcterms:modified xsi:type="dcterms:W3CDTF">{now}</dcterms:modified>'
                       f"<dc:language>{language}</dc:language></cp:coreProperties>", "application/vnd.openxmlformats-package.core-properties+xml")
        self.put(APP, '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
                      "<Application>LAL Air</Application></Properties>", OFFICE + "extended-properties+xml")

    def put(self, name, data, kind=""):
        """Adds a part: XML as text, anything else as bytes. Without a kind its ending says what it is."""
        self.parts[name] = (HEAD + data).encode("utf-8") if isinstance(data, str) else data
        if kind:
            self.kinds[name] = kind if "/" in kind else OFFICE + kind
        return name

    def link(self, owner, kind, target, outside=False):
        """Says that a part uses another one, or an address on the web. Returns the name by which its XML refers to it."""
        links = self.links.setdefault(owner, [])
        kind = kind if "/" in kind else f"{TYPES}/{kind}"
        if (kind, target, outside) not in links:
            links.append((kind, target, outside))
        return f"rId{links.index((kind, target, outside)) + 1}"

    def data(self):
        """The whole file."""
        parts = dict(self.parts)
        for owner, links in self.links.items():
            folder, name = posixpath.split(owner)
            lines = [f'<Relationship Id="rId{i}" Type="{kind}" Target="{clean(target if outside else posixpath.relpath(target, folder or "."))}"'
                     + (' TargetMode="External"/>' if outside else "/>") for i, (kind, target, outside) in enumerate(links, 1)]
            whole = f'{HEAD}<Relationships xmlns="{PACKAGE}/relationships">{"".join(lines)}</Relationships>'
            parts[posixpath.join(folder, "_rels", name + ".rels")] = whole.encode()
        kinds = {"rels": "application/vnd.openxmlformats-package.relationships+xml", "xml": "application/xml", "png": "image/png",
                 "xlsx": OFFICE + "spreadsheetml.sheet"}
        used = {name.rpartition(".")[2] for name in parts}
        listed = "".join(f'<Default Extension="{ending}" ContentType="{kind}"/>' for ending, kind in kinds.items() if ending in used)
        listed += "".join(f'<Override PartName="/{name}" ContentType="{kind}"/>' for name, kind in self.kinds.items())
        file = io.BytesIO()
        with zipfile.ZipFile(file, "w", zipfile.ZIP_DEFLATED) as archive:
            # Programs that read while they receive want this list first.
            archive.writestr("[Content_Types].xml", f'{HEAD}<Types xmlns="{PACKAGE}/content-types">{listed}</Types>')
            for name in sorted(parts, key=lambda name: (name != "_rels/.rels", name != self.main, name)):
                archive.writestr(name, parts[name])
        return file.getvalue()
