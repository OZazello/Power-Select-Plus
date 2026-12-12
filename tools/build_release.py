"""Build the installable ZIP from the current source, with no external packages."""

import ast
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]


def build():
    package = ROOT / "power_select"
    tree = ast.parse((package / "__init__.py").read_text(encoding="utf-8-sig"))
    info = next(
        ast.literal_eval(node.value)
        for node in tree.body
        if isinstance(node, ast.Assign)
        and any(
            isinstance(target, ast.Name) and target.id == "bl_info"
            for target in node.targets
        )
    )
    version = info["version"]
    label = ".".join(map(str, version[:2] if version[2] == 0 else version))
    destination = ROOT / "dist" / f"Power_Select_Plus_v{label}.zip"
    destination.parent.mkdir(exist_ok=True)
    with ZipFile(destination, "w", ZIP_DEFLATED) as archive:
        for source in sorted(package.rglob("*")):
            if (
                source.is_file()
                and "__pycache__" not in source.parts
                and source.suffix != ".pyc"
            ):
                archive.write(source, source.relative_to(ROOT).as_posix())
        for name in ("AUTHORS.md", "THIRD_PARTY_NOTICES.md"):
            archive.write(ROOT / name, f"power_select/{name}")
        for source in sorted((ROOT / "licenses").glob("*")):
            if source.is_file():
                archive.write(source, f"power_select/licenses/{source.name}")
    print(destination)
    return destination


if __name__ == "__main__":
    build()
