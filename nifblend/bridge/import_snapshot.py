"""Synchronous import rollback without purging pre-existing Blender data."""


class ImportSnapshot:
    def __init__(self, bpy, context):
        self.bpy = bpy
        self.context = context
        self.previous_ids = set(bpy.data.user_map())
        self.image_color_spaces = {
            image: image.colorspace_settings.name
            for image in self.previous_ids
            if hasattr(image, "colorspace_settings")
        }
        self.selected_objects = tuple(getattr(context, "selected_objects", ()))
        view_layer = getattr(context, "view_layer", None)
        self.active_object = view_layer.objects.active if view_layer is not None else None

    def rollback(self) -> None:
        try:
            if getattr(self.context, "mode", "OBJECT") != "OBJECT":
                self.bpy.ops.object.mode_set(mode="OBJECT")
            created = set(self.bpy.data.user_map()) - self.previous_ids
            if created:
                self.bpy.data.batch_remove(ids=created)
        finally:
            for image, color_space in self.image_color_spaces.items():
                if image.colorspace_settings.name != color_space:
                    image.colorspace_settings.name = color_space
            for obj in getattr(self.context, "selected_objects", ()):
                obj.select_set(False)
            for obj in self.selected_objects:
                obj.select_set(True)
            view_layer = getattr(self.context, "view_layer", None)
            if view_layer is not None:
                view_layer.objects.active = self.active_object
