"""Build the same installable extension for GitHub and Blender Extensions (Python 3.11+)."""
import ast
import hashlib
from pathlib import Path
import tomllib
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "power_select"


def build():
    manifest = (ROOT / "extension/blender_manifest.toml").read_bytes()
    meta = tomllib.loads(manifest.decode())
    version = meta["version"]
    target = ROOT / "dist" / f"Power_Select_Plus_v{version}.zip"
    target.parent.mkdir(exist_ok=True)
    files = {"blender_manifest.toml": manifest}
    for name in ("LICENSE", "AUTHORS.md", "THIRD_PARTY_NOTICES.md", "licenses/CC0-1.0.txt"):
        files[name] = (ROOT / name).read_bytes()
    for path in sorted(PACKAGE.rglob("*.py")):
        name = path.relative_to(PACKAGE).as_posix()
        source = path.read_text(encoding="utf-8-sig")
        if name == "__init__.py":
            # Keep source imports usable for tests, but ship only the manifest.
            node, = (n for n in ast.parse(source).body if isinstance(n, ast.Assign)
                     and any(isinstance(t, ast.Name) and t.id == "bl_info" for t in n.targets))
            info = ast.literal_eval(node.value)
            if ".".join(map(str, info["version"])) != version:
                raise ValueError("Source and manifest versions differ")
            lines = source.splitlines(keepends=True)
            del lines[node.lineno - 1:node.end_lineno]
            source = "".join(lines)
        compile(source, name, "exec")
        files[name] = source.encode()
    icon = "icons/power_select.power_select.dat"
    with ZipFile(target, "w") as archive:
        archive.writestr(ZipInfo(icon), (PACKAGE / icon).read_bytes(), ZIP_DEFLATED)
        for name, data in files.items():
            archive.writestr(ZipInfo(name), data.replace(b"\r\n", b"\n"), ZIP_DEFLATED)
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    target.with_suffix(".sha256").write_bytes(f"{digest}  {target.name}\n".encode())
    print(target, digest)
    return target


if __name__ == "__main__":
    build()
