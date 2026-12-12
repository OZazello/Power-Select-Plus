"""Test the Install from Disk path in an isolated, temporary Blender profile."""

import ast
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import addon_utils
import bpy

ROOT = Path(__file__).resolve().parents[1]
PREVIOUS_ZIP = Path(
    os.environ.get("POWER_SELECT_PREVIOUS_ADDON_ZIP", ROOT / "power_select_v_3.7.7.zip")
)
PROFILE_ENV = "POWER_SELECT_LIVE_UPGRADE_PROFILE"


def archive_info(path):
    with ZipFile(path) as archive:
        tree = ast.parse(archive.read("power_select/__init__.py").decode("utf-8-sig"))
    return next(
        ast.literal_eval(node.value)
        for node in tree.body
        if isinstance(node, ast.Assign)
        and any(
            isinstance(target, ast.Name) and target.id == "bl_info"
            for target in node.targets
        )
    )


def check_live_upgrade(candidate, profile, orphan_components):
    repo = next(
        repo.module
        for repo in bpy.context.preferences.extensions.repos
        if repo.enabled and not repo.use_remote_url
    )
    install = bpy.ops.extensions.package_install_files
    install(filepath=str(PREVIOUS_ZIP), repo=repo, enable_on_install=True)
    previous = sys.modules["power_select"]
    assert previous.bl_info["version"] == archive_info(PREVIOUS_ZIP)["version"]
    if previous.bl_info["version"] == (3, 7, 7):
        assert previous.preferences == bpy.context.preferences
    assert addon_utils.check("power_select")[1]
    old_operator = previous.ops.POWERTOOLS_select_move
    old_prefs = bpy.context.preferences.addons["power_select"].preferences
    if hasattr(old_prefs, "ps_outline_highlight"):
        old_prefs.ps_outline_highlight = True
    bpy.ops.preferences.addon_disable(module="power_select")

    # Reinstall with the previous module still cached, as after uninstalling in the UI.
    installed = Path(previous.__file__).resolve().parent
    assert installed == profile / "scripts" / "addons" / "power_select"
    installed.rename(profile / "previous_package")
    assert not any(
        addon.__name__ == "power_select" for addon in addon_utils.modules(refresh=True)
    )
    assert sys.modules["power_select"] is previous
    if orphan_components:
        # Blender drops the package after a registration error and leaves its submodules.
        del sys.modules["power_select"]
        assert sys.modules["power_select.code.ops"] is previous.ops

    install(filepath=str(candidate), repo=repo, enable_on_install=True)
    current = sys.modules["power_select"]
    expected_version = archive_info(candidate)["version"]
    assert current.bl_info["version"] == expected_version
    assert current.bl_info["name"] == archive_info(candidate)["name"]
    assert addon_utils.check("power_select") == (True, True)
    assert current.ops.POWERTOOLS_select_move is not old_operator
    assert "restore_defaults" in dir(bpy.ops.power_select)
    assert (
        bpy.context.preferences.addons["power_select"].preferences.ps_edge_pick_radius
        == 16
    )
    scenario = "cached submodules only" if orphan_components else "cached package"
    print(f"Power Select Install from Disk regression passed ({scenario})", flush=True)


def main():
    arguments = sys.argv[sys.argv.index("--") + 1 :]
    candidate = Path(arguments[0]).resolve(strict=True)
    profile = os.environ.get(PROFILE_ENV)
    if profile:
        assert Path(bpy.utils.user_resource("SCRIPTS")).resolve() == (
            Path(profile).resolve() / "scripts"
        )
        sys.dont_write_bytecode = True
        check_live_upgrade(
            candidate, Path(profile).resolve(), "--orphan-components" in arguments
        )
        return

    for options in ([], ["--orphan-components"]):
        with TemporaryDirectory(prefix="power-select-upgrade-") as directory:
            profile = Path(directory).resolve()
            scripts = profile / "scripts"
            scripts.mkdir()
            environment = os.environ | {
                PROFILE_ENV: str(profile),
                "BLENDER_USER_RESOURCES": str(profile),
                "BLENDER_USER_SCRIPTS": str(scripts),
                "BLENDER_USER_CONFIG": str(profile / "config"),
            }
            subprocess.run(
                [
                    bpy.app.binary_path,
                    "--background",
                    "--factory-startup",
                    "--disable-autoexec",
                    "--python-exit-code",
                    "1",
                    "--python",
                    str(Path(__file__).resolve()),
                    "--",
                    str(candidate),
                    *options,
                ],
                env=environment,
                check=True,
            )


if __name__ == "__main__":
    main()
