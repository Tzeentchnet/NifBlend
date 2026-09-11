"""Import one Starfield NIF and its supported textures from explicit BA2 archives."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

import bpy
from bpy.props import BoolProperty, StringProperty
from bpy.types import Operator
from bpy_extras.io_utils import ImportHelper

from ..bridge.games.starfield_archive import stage_starfield_model
from ..io.ba2 import BA2Archive


class NIFBLEND_OT_import_ba2(Operator, ImportHelper):
    """Import a selected Starfield archive member with optional texture preview."""

    bl_idname = "nifblend.import_ba2"
    bl_label = "Import Starfield BA2"
    bl_options = {"REGISTER", "UNDO"}
    filename_ext = ".ba2"

    filter_glob: StringProperty(default="*.ba2", options={"HIDDEN"})  # type: ignore[valid-type]
    nif_path: StringProperty(
        name="NIF Path",
        description="Game-relative NIF filename inside the selected archive",
    )  # type: ignore[valid-type]
    import_materials: BoolProperty(
        name="Import Materials",
        description="Load supported material graphs and textures; disable for geometry only",
        default=True,
    )  # type: ignore[valid-type]
    texture_archive: StringProperty(
        name="Texture Archive",
        description="Optional companion DX10 BA2 archive",
        subtype="FILE_PATH",
    )  # type: ignore[valid-type]

    def execute(self, context):
        if getattr(context, "mode", "OBJECT") != "OBJECT":
            self.report({"ERROR"}, "Switch to Object Mode before importing a BA2 asset")
            return {"CANCELLED"}
        staging = None
        success = False
        import_materials = bool(getattr(self, "import_materials", True))
        try:
            archives = [BA2Archive(bpy.path.abspath(self.filepath))]
            if import_materials and self.texture_archive:
                archives.append(BA2Archive(bpy.path.abspath(self.texture_archive)))
            if not self.nif_path:
                choices = [name for name in archives[0].entries if name.endswith(".nif")]
                raise ValueError("Set NIF Path to an archive member: " + ", ".join(choices[:12]))
            cache = Path(
                bpy.utils.user_resource("DATAFILES", path="nifblend/ba2-cache", create=True)
            )
            staging = Path(tempfile.mkdtemp(prefix="model-", dir=cache))
            nif = stage_starfield_model(
                archives, self.nif_path, staging, import_materials=import_materials
            )
            result = bpy.ops.nifblend.import_nif(
                filepath=str(nif),
                starfield_data_root=str(staging),
                starfield_import_materials=import_materials,
                require_starfield_textures=import_materials,
            )
            success = result == {"FINISHED"}
            if success:
                self.report({"INFO"}, f"Imported packed model; staged assets: {staging}")
            return result
        except Exception as error:
            self.report({"ERROR"}, f"Failed to import packed model: {error}")
            return {"CANCELLED"}
        finally:
            if staging is not None and not success:
                try:
                    shutil.rmtree(staging)
                except OSError as error:
                    self.report(
                        {"WARNING"}, f"Could not remove failed-import cache {staging}: {error}"
                    )
