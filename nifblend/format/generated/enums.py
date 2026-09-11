"""Generated NIF enums and bitflag types.

DO NOT EDIT — regenerate via `python -m tools.codegen`.
"""

from __future__ import annotations

from enum import IntEnum, IntFlag

__all__ = ['AccumFlags', 'AlphaFormat', 'AlphaFunction', 'AnimNoteType', 'AnimType', 'ApplyMode', 'AspectFlags', 'BSCPCullingType', 'BSDismemberBodyPartType', 'BSLightingShaderType', 'BSPartFlag', 'BSShaderCRC32', 'BSShaderFlags', 'BSShaderFlags2', 'BSShaderType', 'BSShaderType155', 'BSValueNodeFlags', 'BillboardMode', 'BipedPart', 'BoundVolumeType', 'BroadPhaseType', 'ConsistencyType', 'ConstraintPriority', 'CycleType', 'DecayType', 'EffectShaderControlledColor', 'EffectShaderControlledVariable', 'EndianType', 'Fallout3HavokMaterial', 'Fallout3Layer', 'Fallout4ShaderPropertyFlags1', 'Fallout4ShaderPropertyFlags2', 'ForceType', 'ImageType', 'InterpBlendFlags', 'KeyType', 'LightingShaderControlledFloat', 'MipMapFormat', 'NiNBTMethod', 'NiPSysModifierOrder', 'NiSwitchFlags', 'OblivionHavokMaterial', 'OblivionLayer', 'PixelComponent', 'PixelFormat', 'PixelLayout', 'PixelRepresentation', 'PixelTiling', 'ShadeFlags', 'SkyrimHavokMaterial', 'SkyrimLayer', 'SkyrimShaderPropertyFlags1', 'SkyrimShaderPropertyFlags2', 'SpecularFlags', 'SymmetryType', 'TestFunction', 'TexClampMode', 'TexFilterMode', 'TransformMethod', 'VertexAttribute', 'bhkCMSMatType', 'bhkCOFlags', 'hkDeactivatorType', 'hkMoppCodeBuildType', 'hkMotionType', 'hkQualityType', 'hkResponseType', 'hkSolverDeactivation', 'hkWeldingType']


class AlphaFormat(IntEnum):
    """Describes how transparency is handled in an NiTexture."""

    ALPHA_NONE = 0
    ALPHA_BINARY = 1
    ALPHA_SMOOTH = 2
    ALPHA_DEFAULT = 3


class AlphaFunction(IntEnum):
    """Describes alpha blend modes for NiAlphaProperty."""

    ONE = 0
    ZERO = 1
    SRC_COLOR = 2
    INV_SRC_COLOR = 3
    DEST_COLOR = 4
    INV_DEST_COLOR = 5
    SRC_ALPHA = 6
    INV_SRC_ALPHA = 7
    DEST_ALPHA = 8
    INV_DEST_ALPHA = 9
    SRC_ALPHA_SATURATE = 10


class AnimNoteType(IntEnum):
    """Anim note types."""

    ANT_INVALID = 0
    ANT_GRABIK = 1
    ANT_LOOKIK = 2


class AnimType(IntEnum):
    APP_TIME = 0
    APP_INIT = 1


class ApplyMode(IntEnum):
    """Describes how the vertex colors are blended with the filtered texture color."""

    APPLY_REPLACE = 0
    APPLY_DECAL = 1
    APPLY_MODULATE = 2
    APPLY_HILIGHT = 3
    APPLY_HILIGHT2 = 4


class BSCPCullingType(IntEnum):
    """Culling modes for multi bound nodes."""

    CULL_NORMAL = 0
    CULL_ALLPASS = 1
    CULL_ALLFAIL = 2
    CULL_IGNOREMULTIBOUNDS = 3
    CULL_FORCEMULTIBOUNDSNOUPDATE = 4


class BSDismemberBodyPartType(IntEnum):
    """Biped bodypart data used for visibility control of triangles.  Options are Fallout 3, except where marked for Skyrim (uses SBP prefix)
        Skyrim BP names are listed only for vanilla names, different creatures have different defnitions for naming."""

    BP_TORSO = 0
    BP_HEAD = 1
    BP_HEAD2 = 2
    BP_LEFTARM = 3
    BP_LEFTARM2 = 4
    BP_RIGHTARM = 5
    BP_RIGHTARM2 = 6
    BP_LEFTLEG = 7
    BP_LEFTLEG2 = 8
    BP_LEFTLEG3 = 9
    BP_RIGHTLEG = 10
    BP_RIGHTLEG2 = 11
    BP_RIGHTLEG3 = 12
    BP_BRAIN = 13
    SBP_30_HEAD = 30
    SBP_31_HAIR = 31
    SBP_32_BODY = 32
    SBP_33_HANDS = 33
    SBP_34_FOREARMS = 34
    SBP_35_AMULET = 35
    SBP_36_RING = 36
    SBP_37_FEET = 37
    SBP_38_CALVES = 38
    SBP_39_SHIELD = 39
    SBP_40_TAIL = 40
    SBP_41_LONGHAIR = 41
    SBP_42_CIRCLET = 42
    SBP_43_EARS = 43
    SBP_44_DRAGON_BLOODHEAD_OR_MOD_MOUTH = 44
    SBP_45_DRAGON_BLOODWINGL_OR_MOD_NECK = 45
    SBP_46_DRAGON_BLOODWINGR_OR_MOD_CHEST_PRIMARY = 46
    SBP_47_DRAGON_BLOODTAIL_OR_MOD_BACK = 47
    SBP_48_MOD_MISC1 = 48
    SBP_49_MOD_PELVIS_PRIMARY = 49
    SBP_50_DECAPITATEDHEAD = 50
    SBP_51_DECAPITATE = 51
    SBP_52_MOD_PELVIS_SECONDARY = 52
    SBP_53_MOD_LEG_RIGHT = 53
    SBP_54_MOD_LEG_LEFT = 54
    SBP_55_MOD_FACE_JEWELRY = 55
    SBP_56_MOD_CHEST_SECONDARY = 56
    SBP_57_MOD_SHOULDER = 57
    SBP_58_MOD_ARM_LEFT = 58
    SBP_59_MOD_ARM_RIGHT = 59
    SBP_60_MOD_MISC2 = 60
    SBP_61_FX01 = 61
    BP_SECTIONCAP_HEAD = 101
    BP_SECTIONCAP_HEAD2 = 102
    BP_SECTIONCAP_LEFTARM = 103
    BP_SECTIONCAP_LEFTARM2 = 104
    BP_SECTIONCAP_RIGHTARM = 105
    BP_SECTIONCAP_RIGHTARM2 = 106
    BP_SECTIONCAP_LEFTLEG = 107
    BP_SECTIONCAP_LEFTLEG2 = 108
    BP_SECTIONCAP_LEFTLEG3 = 109
    BP_SECTIONCAP_RIGHTLEG = 110
    BP_SECTIONCAP_RIGHTLEG2 = 111
    BP_SECTIONCAP_RIGHTLEG3 = 112
    BP_SECTIONCAP_BRAIN = 113
    SBP_130_HEAD = 130
    SBP_131_HAIR = 131
    SBP_132_HAIR = 132
    SBP_141_LONGHAIR = 141
    SBP_142_CIRCLET = 142
    SBP_143_EARS = 143
    SBP_150_DECAPITATEDHEAD = 150
    BP_TORSOCAP_HEAD = 201
    BP_TORSOCAP_HEAD2 = 202
    BP_TORSOCAP_LEFTARM = 203
    BP_TORSOCAP_LEFTARM2 = 204
    BP_TORSOCAP_RIGHTARM = 205
    BP_TORSOCAP_RIGHTARM2 = 206
    BP_TORSOCAP_LEFTLEG = 207
    BP_TORSOCAP_LEFTLEG2 = 208
    BP_TORSOCAP_LEFTLEG3 = 209
    BP_TORSOCAP_RIGHTLEG = 210
    BP_TORSOCAP_RIGHTLEG2 = 211
    BP_TORSOCAP_RIGHTLEG3 = 212
    BP_TORSOCAP_BRAIN = 213
    SBP_230_HEAD = 230
    BP_TORSOSECTION_HEAD = 1000
    BP_TORSOSECTION_HEAD2 = 2000
    BP_TORSOSECTION_LEFTARM = 3000
    BP_TORSOSECTION_LEFTARM2 = 4000
    BP_TORSOSECTION_RIGHTARM = 5000
    BP_TORSOSECTION_RIGHTARM2 = 6000
    BP_TORSOSECTION_LEFTLEG = 7000
    BP_TORSOSECTION_LEFTLEG2 = 8000
    BP_TORSOSECTION_LEFTLEG3 = 9000
    BP_TORSOSECTION_RIGHTLEG = 10000
    BP_TORSOSECTION_RIGHTLEG2 = 11000
    BP_TORSOSECTION_RIGHTLEG3 = 12000
    BP_TORSOSECTION_BRAIN = 13000


class BSLightingShaderType(IntEnum):
    """Values for configuring the shader type in a BSLightingShaderProperty"""

    Default = 0
    Environment_Map = 1
    Glow_Shader = 2
    Parallax = 3
    Face_Tint = 4
    Skin_Tint = 5
    Hair_Tint = 6
    Parallax_Occ = 7
    Multitexture_Landscape = 8
    LOD_Landscape = 9
    Snow = 10
    MultiLayer_Parallax = 11
    Tree_Anim = 12
    LOD_Objects = 13
    Sparkle_Snow = 14
    LOD_Objects_HD = 15
    Eye_Envmap = 16
    Cloud = 17
    LOD_Landscape_Noise = 18
    Multitexture_Landscape_LOD_Blend = 19
    FO4_Dismemberment = 20


class BSShaderCRC32(IntEnum):
    CAST_SHADOWS = 1563274220
    ZBUFFER_TEST = 1740048692
    ZBUFFER_WRITE = 3166356979
    TWO_SIDED = 759557230
    VERTEXCOLORS = 348504749
    PBR = 731263983
    SKINNED = 3744563888
    ENVMAP = 2893749418
    VERTEX_ALPHA = 2333069810
    FACE = 314919375
    GRAYSCALE_TO_PALETTE_COLOR = 442246519
    DECAL = 3849131744
    DYNAMIC_DECAL = 1576614759
    HAIRTINT = 1264105798
    SKIN_TINT = 1483897208
    EMIT_ENABLED = 2262553490
    GLOWMAP = 2399422528
    REFRACTION = 1957349758
    REFRACTION_FALLOFF = 902349195
    NOFADE = 2994043788
    INVERTED_FADE_PATTERN = 3030867718
    RGB_FALLOFF = 3448946507
    EXTERNAL_EMITTANCE = 2150459555
    MODELSPACENORMALS = 2548465567
    TRANSFORM_CHANGED = 3196772338
    EFFECT_LIGHTING = 3473438218
    FALLOFF = 3980660124
    SOFT_EFFECT = 3503164976
    GRAYSCALE_TO_PALETTE_ALPHA = 2901038324
    WEAPON_BLOOD = 2078326675
    LOD_OBJECTS = 2896726515
    NO_EXPOSURE = 3707406987


class BSShaderType(IntEnum):
    """FO3 Shader Type"""

    SHADER_TALL_GRASS = 0
    SHADER_DEFAULT = 1
    SHADER_SKY = 10
    SHADER_SKIN = 14
    SHADER_UNKNOWN = 15
    SHADER_WATER = 17
    SHADER_LIGHTING30 = 29
    SHADER_TILE = 32
    SHADER_NOLIGHTING = 33


class BSShaderType155(IntEnum):
    """Values for configuring the shader type in a BSLightingShaderProperty"""

    Default = 0
    Glow = 2
    Face_Tint = 3
    Skin_Tint = 4
    Hair_Tint = 5
    Eye_Envmap = 12
    Terrain = 17


class BillboardMode(IntEnum):
    """Determines the way the billboard will react to the camera.
        Billboard mode is stored in lowest 3 bits although Oblivion vanilla nifs uses values higher than 7."""

    ALWAYS_FACE_CAMERA = 0
    ROTATE_ABOUT_UP = 1
    RIGID_FACE_CAMERA = 2
    ALWAYS_FACE_CENTER = 3
    RIGID_FACE_CENTER = 4
    BSROTATE_ABOUT_UP = 5
    ROTATE_ABOUT_UP2 = 9
    UNKNOWN_8 = 8
    UNKNOWN_10 = 10
    UNKNOWN_11 = 11
    UNKNOWN_12 = 12


class BipedPart(IntEnum):
    P_OTHER = 0
    P_HEAD = 1
    P_BODY = 2
    P_SPINE1 = 3
    P_SPINE2 = 4
    P_L_UPPER_ARM = 5
    P_L_FOREARM = 6
    P_L_HAND = 7
    P_L_THIGH = 8
    P_L_CALF = 9
    P_L_FOOT = 10
    P_R_UPPER_ARM = 11
    P_R_FOREARM = 12
    P_R_HAND = 13
    P_R_THIGH = 14
    P_R_CALF = 15
    P_R_FOOT = 16
    P_TAIL = 17
    P_SHIELD = 18
    P_QUIVER = 19
    P_WEAPON = 20
    P_PONYTAIL = 21
    P_WING = 22
    P_PACK = 23
    P_CHAIN = 24
    P_ADDON_HEAD = 25
    P_ADDON_CHEST = 26
    P_ADDON_LEG = 27
    P_ADDON_ARM = 28


class BoundVolumeType(IntEnum):
    BASE_BV = 4294967295
    SPHERE_BV = 0
    BOX_BV = 1
    CAPSULE_BV = 2
    UNION_BV = 4
    HALFSPACE_BV = 5


class BroadPhaseType(IntEnum):
    BROAD_PHASE_INVALID = 0
    BROAD_PHASE_ENTITY = 1
    BROAD_PHASE_PHANTOM = 2
    BROAD_PHASE_BORDER = 3


class ConsistencyType(IntEnum):
    """Used by NiGeometryData to control the volatility of the mesh.
        Consistency Type is masked to only the upper 4 bits (0xF000). Dirty mask is the lower 12 (0x0FFF) but only used at runtime."""

    CT_MUTABLE = 0
    CT_STATIC = 16384
    CT_VOLATILE = 32768


class ConstraintPriority(IntEnum):
    """hkpConstraintInstance::ConstraintPriority. Priority used for the constraint.
        Values 2, 4, and 5 are unused or internal use only."""

    PRIORITY_INVALID = 0
    PRIORITY_PSI = 1
    PRIORITY_TOI = 3


class CycleType(IntEnum):
    """The animation cyle behavior."""

    CYCLE_LOOP = 0
    CYCLE_REVERSE = 1
    CYCLE_CLAMP = 2


class DecayType(IntEnum):
    """Describes the decay function of bomb forces."""

    DECAY_NONE = 0
    DECAY_LINEAR = 1
    DECAY_EXPONENTIAL = 2


class EffectShaderControlledColor(IntEnum):
    """An unsigned 32-bit integer, describing which color in BSEffectShaderProperty to animate."""

    Emissive_Color = 0


class EffectShaderControlledVariable(IntEnum):
    """An unsigned 32-bit integer, describing which float variable in BSEffectShaderProperty to animate."""

    EmissiveMultiple = 0
    Falloff_Start_Angle = 1
    Falloff_Stop_Angle = 2
    Falloff_Start_Opacity = 3
    Falloff_Stop_Opacity = 4
    Alpha_Transparency = 5
    U_Offset = 6
    U_Scale = 7
    V_Offset = 8
    V_Scale = 9
    Unknown_11 = 11
    Unknown_12 = 12
    Unknown_13 = 13
    Unknown_14 = 14


class EndianType(IntEnum):
    ENDIAN_BIG = 0
    ENDIAN_LITTLE = 1


class Fallout3HavokMaterial(IntEnum):
    """Bethesda Havok. Material descriptor for a Havok shape in Fallout 3 and Fallout NV."""

    FO_HAV_MAT_STONE = 0
    FO_HAV_MAT_CLOTH = 1
    FO_HAV_MAT_DIRT = 2
    FO_HAV_MAT_GLASS = 3
    FO_HAV_MAT_GRASS = 4
    FO_HAV_MAT_METAL = 5
    FO_HAV_MAT_ORGANIC = 6
    FO_HAV_MAT_SKIN = 7
    FO_HAV_MAT_WATER = 8
    FO_HAV_MAT_WOOD = 9
    FO_HAV_MAT_HEAVY_STONE = 10
    FO_HAV_MAT_HEAVY_METAL = 11
    FO_HAV_MAT_HEAVY_WOOD = 12
    FO_HAV_MAT_CHAIN = 13
    FO_HAV_MAT_BOTTLECAP = 14
    FO_HAV_MAT_ELEVATOR = 15
    FO_HAV_MAT_HOLLOW_METAL = 16
    FO_HAV_MAT_SHEET_METAL = 17
    FO_HAV_MAT_SAND = 18
    FO_HAV_MAT_BROKEN_CONCRETE = 19
    FO_HAV_MAT_VEHICLE_BODY = 20
    FO_HAV_MAT_VEHICLE_PART_SOLID = 21
    FO_HAV_MAT_VEHICLE_PART_HOLLOW = 22
    FO_HAV_MAT_BARREL = 23
    FO_HAV_MAT_BOTTLE = 24
    FO_HAV_MAT_SODA_CAN = 25
    FO_HAV_MAT_PISTOL = 26
    FO_HAV_MAT_RIFLE = 27
    FO_HAV_MAT_SHOPPING_CART = 28
    FO_HAV_MAT_LUNCHBOX = 29
    FO_HAV_MAT_BABY_RATTLE = 30
    FO_HAV_MAT_RUBBER_BALL = 31
    FO_HAV_MAT_STONE_PLATFORM = 32
    FO_HAV_MAT_CLOTH_PLATFORM = 33
    FO_HAV_MAT_DIRT_PLATFORM = 34
    FO_HAV_MAT_GLASS_PLATFORM = 35
    FO_HAV_MAT_GRASS_PLATFORM = 36
    FO_HAV_MAT_METAL_PLATFORM = 37
    FO_HAV_MAT_ORGANIC_PLATFORM = 38
    FO_HAV_MAT_SKIN_PLATFORM = 39
    FO_HAV_MAT_WATER_PLATFORM = 40
    FO_HAV_MAT_WOOD_PLATFORM = 41
    FO_HAV_MAT_HEAVY_STONE_PLATFORM = 42
    FO_HAV_MAT_HEAVY_METAL_PLATFORM = 43
    FO_HAV_MAT_HEAVY_WOOD_PLATFORM = 44
    FO_HAV_MAT_CHAIN_PLATFORM = 45
    FO_HAV_MAT_BOTTLECAP_PLATFORM = 46
    FO_HAV_MAT_ELEVATOR_PLATFORM = 47
    FO_HAV_MAT_HOLLOW_METAL_PLATFORM = 48
    FO_HAV_MAT_SHEET_METAL_PLATFORM = 49
    FO_HAV_MAT_SAND_PLATFORM = 50
    FO_HAV_MAT_BROKEN_CONCRETE_PLATFORM = 51
    FO_HAV_MAT_VEHICLE_BODY_PLATFORM = 52
    FO_HAV_MAT_VEHICLE_PART_SOLID_PLATFORM = 53
    FO_HAV_MAT_VEHICLE_PART_HOLLOW_PLATFORM = 54
    FO_HAV_MAT_BARREL_PLATFORM = 55
    FO_HAV_MAT_BOTTLE_PLATFORM = 56
    FO_HAV_MAT_SODA_CAN_PLATFORM = 57
    FO_HAV_MAT_PISTOL_PLATFORM = 58
    FO_HAV_MAT_RIFLE_PLATFORM = 59
    FO_HAV_MAT_SHOPPING_CART_PLATFORM = 60
    FO_HAV_MAT_LUNCHBOX_PLATFORM = 61
    FO_HAV_MAT_BABY_RATTLE_PLATFORM = 62
    FO_HAV_MAT_RUBBER_BALL_PLATFORM = 63
    FO_HAV_MAT_STONE_STAIRS = 64
    FO_HAV_MAT_CLOTH_STAIRS = 65
    FO_HAV_MAT_DIRT_STAIRS = 66
    FO_HAV_MAT_GLASS_STAIRS = 67
    FO_HAV_MAT_GRASS_STAIRS = 68
    FO_HAV_MAT_METAL_STAIRS = 69
    FO_HAV_MAT_ORGANIC_STAIRS = 70
    FO_HAV_MAT_SKIN_STAIRS = 71
    FO_HAV_MAT_WATER_STAIRS = 72
    FO_HAV_MAT_WOOD_STAIRS = 73
    FO_HAV_MAT_HEAVY_STONE_STAIRS = 74
    FO_HAV_MAT_HEAVY_METAL_STAIRS = 75
    FO_HAV_MAT_HEAVY_WOOD_STAIRS = 76
    FO_HAV_MAT_CHAIN_STAIRS = 77
    FO_HAV_MAT_BOTTLECAP_STAIRS = 78
    FO_HAV_MAT_ELEVATOR_STAIRS = 79
    FO_HAV_MAT_HOLLOW_METAL_STAIRS = 80
    FO_HAV_MAT_SHEET_METAL_STAIRS = 81
    FO_HAV_MAT_SAND_STAIRS = 82
    FO_HAV_MAT_BROKEN_CONCRETE_STAIRS = 83
    FO_HAV_MAT_VEHICLE_BODY_STAIRS = 84
    FO_HAV_MAT_VEHICLE_PART_SOLID_STAIRS = 85
    FO_HAV_MAT_VEHICLE_PART_HOLLOW_STAIRS = 86
    FO_HAV_MAT_BARREL_STAIRS = 87
    FO_HAV_MAT_BOTTLE_STAIRS = 88
    FO_HAV_MAT_SODA_CAN_STAIRS = 89
    FO_HAV_MAT_PISTOL_STAIRS = 90
    FO_HAV_MAT_RIFLE_STAIRS = 91
    FO_HAV_MAT_SHOPPING_CART_STAIRS = 92
    FO_HAV_MAT_LUNCHBOX_STAIRS = 93
    FO_HAV_MAT_BABY_RATTLE_STAIRS = 94
    FO_HAV_MAT_RUBBER_BALL_STAIRS = 95
    FO_HAV_MAT_STONE_STAIRS_PLATFORM = 96
    FO_HAV_MAT_CLOTH_STAIRS_PLATFORM = 97
    FO_HAV_MAT_DIRT_STAIRS_PLATFORM = 98
    FO_HAV_MAT_GLASS_STAIRS_PLATFORM = 99
    FO_HAV_MAT_GRASS_STAIRS_PLATFORM = 100
    FO_HAV_MAT_METAL_STAIRS_PLATFORM = 101
    FO_HAV_MAT_ORGANIC_STAIRS_PLATFORM = 102
    FO_HAV_MAT_SKIN_STAIRS_PLATFORM = 103
    FO_HAV_MAT_WATER_STAIRS_PLATFORM = 104
    FO_HAV_MAT_WOOD_STAIRS_PLATFORM = 105
    FO_HAV_MAT_HEAVY_STONE_STAIRS_PLATFORM = 106
    FO_HAV_MAT_HEAVY_METAL_STAIRS_PLATFORM = 107
    FO_HAV_MAT_HEAVY_WOOD_STAIRS_PLATFORM = 108
    FO_HAV_MAT_CHAIN_STAIRS_PLATFORM = 109
    FO_HAV_MAT_BOTTLECAP_STAIRS_PLATFORM = 110
    FO_HAV_MAT_ELEVATOR_STAIRS_PLATFORM = 111
    FO_HAV_MAT_HOLLOW_METAL_STAIRS_PLATFORM = 112
    FO_HAV_MAT_SHEET_METAL_STAIRS_PLATFORM = 113
    FO_HAV_MAT_SAND_STAIRS_PLATFORM = 114
    FO_HAV_MAT_BROKEN_CONCRETE_STAIRS_PLATFORM = 115
    FO_HAV_MAT_VEHICLE_BODY_STAIRS_PLATFORM = 116
    FO_HAV_MAT_VEHICLE_PART_SOLID_STAIRS_PLATFORM = 117
    FO_HAV_MAT_VEHICLE_PART_HOLLOW_STAIRS_PLATFORM = 118
    FO_HAV_MAT_BARREL_STAIRS_PLATFORM = 119
    FO_HAV_MAT_BOTTLE_STAIRS_PLATFORM = 120
    FO_HAV_MAT_SODA_CAN_STAIRS_PLATFORM = 121
    FO_HAV_MAT_PISTOL_STAIRS_PLATFORM = 122
    FO_HAV_MAT_RIFLE_STAIRS_PLATFORM = 123
    FO_HAV_MAT_SHOPPING_CART_STAIRS_PLATFORM = 124
    FO_HAV_MAT_LUNCHBOX_STAIRS_PLATFORM = 125
    FO_HAV_MAT_BABY_RATTLE_STAIRS_PLATFORM = 126
    FO_HAV_MAT_RUBBER_BALL_STAIRS_PLATFORM = 127


class Fallout3Layer(IntEnum):
    """Bethesda Havok. Describes the collision layer a body belongs to in Fallout 3 and Fallout NV."""

    FOL_UNIDENTIFIED = 0
    FOL_STATIC = 1
    FOL_ANIM_STATIC = 2
    FOL_TRANSPARENT = 3
    FOL_CLUTTER = 4
    FOL_WEAPON = 5
    FOL_PROJECTILE = 6
    FOL_SPELL = 7
    FOL_BIPED = 8
    FOL_TREES = 9
    FOL_PROPS = 10
    FOL_WATER = 11
    FOL_TRIGGER = 12
    FOL_TERRAIN = 13
    FOL_TRAP = 14
    FOL_NONCOLLIDABLE = 15
    FOL_CLOUD_TRAP = 16
    FOL_GROUND = 17
    FOL_PORTAL = 18
    FOL_DEBRIS_SMALL = 19
    FOL_DEBRIS_LARGE = 20
    FOL_ACOUSTIC_SPACE = 21
    FOL_ACTORZONE = 22
    FOL_PROJECTILEZONE = 23
    FOL_GASTRAP = 24
    FOL_SHELLCASING = 25
    FOL_TRANSPARENT_SMALL = 26
    FOL_INVISIBLE_WALL = 27
    FOL_TRANSPARENT_SMALL_ANIM = 28
    FOL_DEADBIP = 29
    FOL_CHARCONTROLLER = 30
    FOL_AVOIDBOX = 31
    FOL_COLLISIONBOX = 32
    FOL_CAMERASPHERE = 33
    FOL_DOORDETECTION = 34
    FOL_CAMERAPICK = 35
    FOL_ITEMPICK = 36
    FOL_LINEOFSIGHT = 37
    FOL_PATHPICK = 38
    FOL_CUSTOMPICK1 = 39
    FOL_CUSTOMPICK2 = 40
    FOL_SPELLEXPLOSION = 41
    FOL_DROPPINGPICK = 42
    FOL_NULL = 43


class ForceType(IntEnum):
    """Describes the type of gravitational force."""

    FORCE_PLANAR = 0
    FORCE_SPHERICAL = 1
    FORCE_UNKNOWN = 2


class ImageType(IntEnum):
    """Determines how the raw image data is stored in NiRawImageData."""

    RGB = 1
    RGBA = 2


class KeyType(IntEnum):
    """The type of animation interpolation (blending) that will be used on the associated key frames."""

    LINEAR_KEY = 1
    QUADRATIC_KEY = 2
    TBC_KEY = 3
    XYZ_ROTATION_KEY = 4
    CONST_KEY = 5


class LightingShaderControlledFloat(IntEnum):
    """An unsigned 32-bit integer, describing which float variable in BSLightingShaderProperty to animate."""

    Refraction_Strength = 0
    Unknown_3 = 3
    Unknown_4 = 4
    Environment_Map_Scale = 8
    Glossiness = 9
    Specular_Strength = 10
    Emissive_Multiple = 11
    Alpha = 12
    Unknown_13 = 13
    Unknown_14 = 14
    U_Offset = 20
    U_Scale = 21
    V_Offset = 22
    V_Scale = 23


class MipMapFormat(IntEnum):
    """Describes how mipmaps are handled in an NiTexture."""

    MIP_FMT_NO = 0
    MIP_FMT_YES = 1
    MIP_FMT_DEFAULT = 2


class NiNBTMethod(IntEnum):
    NBT_METHOD_NONE = 0
    NBT_METHOD_NDL = 1
    NBT_METHOD_MAX = 2
    NBT_METHOD_ATI = 3


class NiPSysModifierOrder(IntEnum):
    """The set order for each derived class of NiPSysModifier.
        Note: For Skyrim, BSPSysStripUpdateModifier is 8000 and for FO3 it is 2500."""

    ORDER_KILLOLDPARTICLES = 0
    ORDER_BSLOD = 1
    ORDER_EMITTER = 1000
    ORDER_SPAWN = 2000
    ORDER_FO3_BSSTRIPUPDATE = 2500
    ORDER_GENERAL = 3000
    ORDER_FORCE = 4000
    ORDER_COLLIDER = 5000
    ORDER_POS_UPDATE = 6000
    ORDER_POSTPOS_UPDATE = 6500
    ORDER_WORLDSHIFT_PARTSPAWN = 6600
    ORDER_BOUND_UPDATE = 7000
    ORDER_SK_BSSTRIPUPDATE = 8000


class OblivionHavokMaterial(IntEnum):
    """Bethesda Havok. Material descriptor for a Havok shape in Oblivion."""

    OB_HAV_MAT_STONE = 0
    OB_HAV_MAT_CLOTH = 1
    OB_HAV_MAT_DIRT = 2
    OB_HAV_MAT_GLASS = 3
    OB_HAV_MAT_GRASS = 4
    OB_HAV_MAT_METAL = 5
    OB_HAV_MAT_ORGANIC = 6
    OB_HAV_MAT_SKIN = 7
    OB_HAV_MAT_WATER = 8
    OB_HAV_MAT_WOOD = 9
    OB_HAV_MAT_HEAVY_STONE = 10
    OB_HAV_MAT_HEAVY_METAL = 11
    OB_HAV_MAT_HEAVY_WOOD = 12
    OB_HAV_MAT_CHAIN = 13
    OB_HAV_MAT_SNOW = 14
    OB_HAV_MAT_STONE_STAIRS = 15
    OB_HAV_MAT_CLOTH_STAIRS = 16
    OB_HAV_MAT_DIRT_STAIRS = 17
    OB_HAV_MAT_GLASS_STAIRS = 18
    OB_HAV_MAT_GRASS_STAIRS = 19
    OB_HAV_MAT_METAL_STAIRS = 20
    OB_HAV_MAT_ORGANIC_STAIRS = 21
    OB_HAV_MAT_SKIN_STAIRS = 22
    OB_HAV_MAT_WATER_STAIRS = 23
    OB_HAV_MAT_WOOD_STAIRS = 24
    OB_HAV_MAT_HEAVY_STONE_STAIRS = 25
    OB_HAV_MAT_HEAVY_METAL_STAIRS = 26
    OB_HAV_MAT_HEAVY_WOOD_STAIRS = 27
    OB_HAV_MAT_CHAIN_STAIRS = 28
    OB_HAV_MAT_SNOW_STAIRS = 29
    OB_HAV_MAT_ELEVATOR = 30
    OB_HAV_MAT_RUBBER = 31


class OblivionLayer(IntEnum):
    """Bethesda Havok. Describes the collision layer a body belongs to in Oblivion."""

    OL_UNIDENTIFIED = 0
    OL_STATIC = 1
    OL_ANIM_STATIC = 2
    OL_TRANSPARENT = 3
    OL_CLUTTER = 4
    OL_WEAPON = 5
    OL_PROJECTILE = 6
    OL_SPELL = 7
    OL_BIPED = 8
    OL_TREES = 9
    OL_PROPS = 10
    OL_WATER = 11
    OL_TRIGGER = 12
    OL_TERRAIN = 13
    OL_TRAP = 14
    OL_NONCOLLIDABLE = 15
    OL_CLOUD_TRAP = 16
    OL_GROUND = 17
    OL_PORTAL = 18
    OL_STAIRS = 19
    OL_CHAR_CONTROLLER = 20
    OL_AVOID_BOX = 21
    OL_UNKNOWN1 = 22
    OL_UNKNOWN2 = 23
    OL_CAMERA_PICK = 24
    OL_ITEM_PICK = 25
    OL_LINE_OF_SIGHT = 26
    OL_PATH_PICK = 27
    OL_CUSTOM_PICK_1 = 28
    OL_CUSTOM_PICK_2 = 29
    OL_SPELL_EXPLOSION = 30
    OL_DROPPING_PICK = 31
    OL_OTHER = 32
    OL_HEAD = 33
    OL_BODY = 34
    OL_SPINE1 = 35
    OL_SPINE2 = 36
    OL_L_UPPER_ARM = 37
    OL_L_FOREARM = 38
    OL_L_HAND = 39
    OL_L_THIGH = 40
    OL_L_CALF = 41
    OL_L_FOOT = 42
    OL_R_UPPER_ARM = 43
    OL_R_FOREARM = 44
    OL_R_HAND = 45
    OL_R_THIGH = 46
    OL_R_CALF = 47
    OL_R_FOOT = 48
    OL_TAIL = 49
    OL_SIDE_WEAPON = 50
    OL_SHIELD = 51
    OL_QUIVER = 52
    OL_BACK_WEAPON = 53
    OL_BACK_WEAPON2 = 54
    OL_PONYTAIL = 55
    OL_WING = 56
    OL_NULL = 57


class PixelComponent(IntEnum):
    """Describes the pixel format used by the NiPixelData object to store a texture."""

    COMP_RED = 0
    COMP_GREEN = 1
    COMP_BLUE = 2
    COMP_ALPHA = 3
    COMP_COMPRESSED = 4
    COMP_OFFSET_U = 5
    COMP_OFFSET_V = 6
    COMP_OFFSET_W = 7
    COMP_OFFSET_Q = 8
    COMP_LUMA = 9
    COMP_HEIGHT = 10
    COMP_VECTOR_X = 11
    COMP_VECTOR_Y = 12
    COMP_VECTOR_Z = 13
    COMP_PADDING = 14
    COMP_INTENSITY = 15
    COMP_INDEX = 16
    COMP_DEPTH = 17
    COMP_STENCIL = 18
    COMP_EMPTY = 19


class PixelFormat(IntEnum):
    """Describes the pixel format used by the NiPixelData object to store a texture."""

    FMT_RGB = 0
    FMT_RGBA = 1
    FMT_PAL = 2
    FMT_PALA = 3
    FMT_DXT1 = 4
    FMT_DXT3 = 5
    FMT_DXT5 = 6
    FMT_RGB24NONINT = 7
    FMT_BUMP = 8
    FMT_BUMPLUMA = 9
    FMT_RENDERSPEC = 10
    FMT_1CH = 11
    FMT_2CH = 12
    FMT_3CH = 13
    FMT_4CH = 14
    FMT_DEPTH_STENCIL = 15
    FMT_UNKNOWN = 16


class PixelLayout(IntEnum):
    """Describes the color depth in an NiTexture."""

    LAY_PALETTIZED_8 = 0
    LAY_HIGH_COLOR_16 = 1
    LAY_TRUE_COLOR_32 = 2
    LAY_COMPRESSED = 3
    LAY_BUMPMAP = 4
    LAY_PALETTIZED_4 = 5
    LAY_DEFAULT = 6
    LAY_SINGLE_COLOR_8 = 7
    LAY_SINGLE_COLOR_16 = 8
    LAY_SINGLE_COLOR_32 = 9
    LAY_DOUBLE_COLOR_32 = 10
    LAY_DOUBLE_COLOR_64 = 11
    LAY_FLOAT_COLOR_32 = 12
    LAY_FLOAT_COLOR_64 = 13
    LAY_FLOAT_COLOR_128 = 14
    LAY_SINGLE_COLOR_4 = 15
    LAY_DEPTH_24_X8 = 16


class PixelRepresentation(IntEnum):
    """Describes how each pixel should be accessed on NiPixelFormat."""

    REP_NORM_INT = 0
    REP_HALF = 1
    REP_FLOAT = 2
    REP_INDEX = 3
    REP_COMPRESSED = 4
    REP_UNKNOWN = 5
    REP_INT = 6


class PixelTiling(IntEnum):
    """Describes whether pixels have been tiled from their standard row-major format to a format optimized for a particular platform."""

    TILE_NONE = 0
    TILE_XENON = 1
    TILE_WII = 2
    TILE_NV_SWIZZLED = 3


class ShadeFlags(IntEnum):
    """Flags for NiShadeProperty"""

    SHADING_HARD = 0
    SHADING_SMOOTH = 1


class SkyrimHavokMaterial(IntEnum):
    """Bethesda Havok. Material descriptor for a Havok shape in Skyrim. CRC32 of the lowercase of the Creation Kit Material Name."""

    SKY_HAV_MAT_NONE = 0
    SKY_HAV_MAT_BROKEN_STONE = 131151687
    SKY_HAV_MAT_MATERIAL_CARRIAGE_WHEEL = 322207473
    SKY_HAV_MAT_MATERIAL_METAL_LIGHT = 346811165
    SKY_HAV_MAT_LIGHT_WOOD = 365420259
    SKY_HAV_MAT_SNOW = 398949039
    SKY_HAV_MAT_GRAVEL = 428587608
    SKY_HAV_MAT_MATERIAL_CHAIN_METAL = 438912228
    SKY_HAV_MAT_BOTTLE = 493553910
    SKY_HAV_MAT_WOOD = 500811281
    SKY_HAV_MAT_SKIN = 591247106
    SKY_HAV_MAT_UNKNOWN_617099282 = 617099282
    SKY_HAV_MAT_BARREL = 732141076
    SKY_HAV_MAT_MATERIAL_CERAMIC_MEDIUM = 781661019
    SKY_HAV_MAT_MATERIAL_BASKET = 790784366
    SKY_HAV_MAT_ICE = 873356572
    SKY_HAV_MAT_STAIRS_GLASS = 880200008
    SKY_HAV_MAT_STAIRS_STONE = 899511101
    SKY_HAV_MAT_WATER = 1024582599
    SKY_HAV_MAT_UNKNOWN_1028101969 = 1028101969
    SKY_HAV_MAT_MATERIAL_BLADE_1HAND = 1060167844
    SKY_HAV_MAT_MATERIAL_BOOK = 1264672850
    SKY_HAV_MAT_MATERIAL_CARPET = 1286705471
    SKY_HAV_MAT_SOLID_METAL = 1288358971
    SKY_HAV_MAT_MATERIAL_AXE_1HAND = 1305674443
    SKY_HAV_MAT_UNKNOWN_1440721808 = 1440721808
    SKY_HAV_MAT_STAIRS_WOOD = 1461712277
    SKY_HAV_MAT_MUD = 1486385281
    SKY_HAV_MAT_MATERIAL_BOULDER_SMALL = 1550912982
    SKY_HAV_MAT_STAIRS_SNOW = 1560365355
    SKY_HAV_MAT_HEAVY_STONE = 1570821952
    SKY_HAV_MAT_UNKNOWN_1574477864 = 1574477864
    SKY_HAV_MAT_UNKNOWN_1591009235 = 1591009235
    SKY_HAV_MAT_MATERIAL_BOWS_STAVES = 1607128641
    SKY_HAV_MAT_MATERIAL_WOOD_AS_STAIRS = 1803571212
    SKY_HAV_MAT_GRASS = 1848600814
    SKY_HAV_MAT_MATERIAL_BOULDER_LARGE = 1885326971
    SKY_HAV_MAT_MATERIAL_STONE_AS_STAIRS = 1886078335
    SKY_HAV_MAT_MATERIAL_BLADE_2HAND = 2022742644
    SKY_HAV_MAT_MATERIAL_BOTTLE_SMALL = 2025794648
    SKY_HAV_MAT_SAND = 2168343821
    SKY_HAV_MAT_HEAVY_METAL = 2229413539
    SKY_HAV_MAT_UNKNOWN_2290050264 = 2290050264
    SKY_HAV_MAT_DRAGON = 2518321175
    SKY_HAV_MAT_MATERIAL_BLADE_1HAND_SMALL = 2617944780
    SKY_HAV_MAT_MATERIAL_SKIN_SMALL = 2632367422
    SKY_HAV_MAT_MATERIAL_POTS_PANS = 2742858142
    SKY_HAV_MAT_STAIRS_BROKEN_STONE = 2892392795
    SKY_HAV_MAT_MATERIAL_SKIN_LARGE = 2965929619
    SKY_HAV_MAT_ORGANIC = 2974920155
    SKY_HAV_MAT_MATERIAL_BONE = 3049421844
    SKY_HAV_MAT_HEAVY_WOOD = 3070783559
    SKY_HAV_MAT_MATERIAL_CHAIN = 3074114406
    SKY_HAV_MAT_DIRT = 3106094762
    SKY_HAV_MAT_MATERIAL_SKIN_METAL_LARGE = 3387452107
    SKY_HAV_MAT_MATERIAL_ARMOR_LIGHT = 3424720541
    SKY_HAV_MAT_MATERIAL_SHIELD_LIGHT = 3448167928
    SKY_HAV_MAT_MATERIAL_COIN = 3589100606
    SKY_HAV_MAT_MATERIAL_SHIELD_HEAVY = 3702389584
    SKY_HAV_MAT_MATERIAL_ARMOR_HEAVY = 3708432437
    SKY_HAV_MAT_MATERIAL_ARROW = 3725505938
    SKY_HAV_MAT_GLASS = 3739830338
    SKY_HAV_MAT_STONE = 3741512247
    SKY_HAV_MAT_MATERIAL_WATER_PUDDLE = 3764646153
    SKY_HAV_MAT_CLOTH = 3839073443
    SKY_HAV_MAT_MATERIAL_SKIN_METAL_SMALL = 3855001958
    SKY_HAV_MAT_WARD = 3895166727
    SKY_HAV_MAT_WEB = 3934839107
    SKY_HAV_MAT_MATERIAL_BLUNT_2HAND = 3969592277
    SKY_HAV_MAT_UNKNOWN_4239621792 = 4239621792
    SKY_HAV_MAT_MATERIAL_BOULDER_MEDIUM = 4283869410
    SKY_HAV_MAT_UNKNOWN_2794252627 = 2794252627
    SKY_HAV_MAT_UNKNOWN_1668849266 = 1668849266
    SKY_HAV_MAT_UNKNOWN_1734341287 = 1734341287
    SKY_HAV_MAT_UNKNOWN_3974071006 = 3974071006
    SKY_HAV_MAT_UNKNOWN_3941234649 = 3941234649
    SKY_HAV_MAT_UNKNOWN_1820198263 = 1820198263


class SkyrimLayer(IntEnum):
    """Bethesda Havok. Describes the collision layer a body belongs to in Skyrim."""

    SKYL_UNIDENTIFIED = 0
    SKYL_STATIC = 1
    SKYL_ANIMSTATIC = 2
    SKYL_TRANSPARENT = 3
    SKYL_CLUTTER = 4
    SKYL_WEAPON = 5
    SKYL_PROJECTILE = 6
    SKYL_SPELL = 7
    SKYL_BIPED = 8
    SKYL_TREES = 9
    SKYL_PROPS = 10
    SKYL_WATER = 11
    SKYL_TRIGGER = 12
    SKYL_TERRAIN = 13
    SKYL_TRAP = 14
    SKYL_NONCOLLIDABLE = 15
    SKYL_CLOUD_TRAP = 16
    SKYL_GROUND = 17
    SKYL_PORTAL = 18
    SKYL_DEBRIS_SMALL = 19
    SKYL_DEBRIS_LARGE = 20
    SKYL_ACOUSTIC_SPACE = 21
    SKYL_ACTORZONE = 22
    SKYL_PROJECTILEZONE = 23
    SKYL_GASTRAP = 24
    SKYL_SHELLCASING = 25
    SKYL_TRANSPARENT_SMALL = 26
    SKYL_INVISIBLE_WALL = 27
    SKYL_TRANSPARENT_SMALL_ANIM = 28
    SKYL_WARD = 29
    SKYL_CHARCONTROLLER = 30
    SKYL_STAIRHELPER = 31
    SKYL_DEADBIP = 32
    SKYL_BIPED_NO_CC = 33
    SKYL_AVOIDBOX = 34
    SKYL_COLLISIONBOX = 35
    SKYL_CAMERASHPERE = 36
    SKYL_DOORDETECTION = 37
    SKYL_CONEPROJECTILE = 38
    SKYL_CAMERAPICK = 39
    SKYL_ITEMPICK = 40
    SKYL_LINEOFSIGHT = 41
    SKYL_PATHPICK = 42
    SKYL_CUSTOMPICK1 = 43
    SKYL_CUSTOMPICK2 = 44
    SKYL_SPELLEXPLOSION = 45
    SKYL_DROPPINGPICK = 46
    SKYL_DEADACTORZONE = 47
    SKYL_TRIGGER_FALLINGTRAP = 48
    SKYL_NAVCUT = 49
    SKYL_CRITTER = 50
    SKYL_SPELLTRIGGER = 51
    SKYL_LIVING_AND_DEAD_ACTORS = 52
    SKYL_DETECTION = 53
    SKYL_TRAP_TRIGGER = 54


class SpecularFlags(IntEnum):
    """Flags for NiSpecularProperty"""

    SPECULAR_DISABLED = 0
    SPECULAR_ENABLED = 1


class SymmetryType(IntEnum):
    """Describes the symmetry type of bomb forces."""

    SPHERICAL_SYMMETRY = 0
    CYLINDRICAL_SYMMETRY = 1
    PLANAR_SYMMETRY = 2


class TestFunction(IntEnum):
    """Describes Z-buffer test modes for NiZBufferProperty.
        \"Less than\" = closer to camera, \"Greater than\" = further from camera."""

    TEST_ALWAYS = 0
    TEST_LESS = 1
    TEST_EQUAL = 2
    TEST_LESS_EQUAL = 3
    TEST_GREATER = 4
    TEST_NOT_EQUAL = 5
    TEST_GREATER_EQUAL = 6
    TEST_NEVER = 7


class TexClampMode(IntEnum):
    """Describes the availiable texture clamp modes, i.e. the behavior of UV mapping outside the [0,1] range."""

    CLAMP_S_CLAMP_T = 0
    CLAMP_S_WRAP_T = 1
    WRAP_S_CLAMP_T = 2
    WRAP_S_WRAP_T = 3


class TexFilterMode(IntEnum):
    """Describes the availiable texture filter modes, i.e. the way the pixels in a texture are displayed on screen."""

    FILTER_NEAREST = 0
    FILTER_BILERP = 1
    FILTER_TRILERP = 2
    FILTER_NEAREST_MIPNEAREST = 3
    FILTER_NEAREST_MIPLERP = 4
    FILTER_BILERP_MIPNEAREST = 5
    FILTER_ANISOTROPIC = 6


class TransformMethod(IntEnum):
    """Describes the order of scaling and rotation matrices. Translate, Scale, Rotation, Center are from TexDesc.
        Back = inverse of Center. FromMaya = inverse of the V axis with a positive translation along V of 1 unit."""

    Maya_Deprecated = 0
    Max = 1
    Maya = 2


class bhkCMSMatType(IntEnum):
    """hkpCompressedMeshShape::MaterialType"""

    SINGLE_VALUE_PER_CHUNK = 1


class hkDeactivatorType(IntEnum):
    """hkpRigidBodyDeactivator::DeactivatorType. Deactivator Type determines which mechanism Havok will use to classify the body as deactivated."""

    DEACTIVATOR_INVALID = 0
    DEACTIVATOR_NEVER = 1
    DEACTIVATOR_SPATIAL = 2


class hkMoppCodeBuildType(IntEnum):
    """hkpMoppCode::BuildType
        A byte describing if MOPP Data is organized into chunks (PS3) or not (PC)"""

    BUILT_WITH_CHUNK_SUBDIVISION = 0
    BUILT_WITHOUT_CHUNK_SUBDIVISION = 1
    BUILD_NOT_SET = 2


class hkMotionType(IntEnum):
    """hkpMotion::MotionType. Motion type of a rigid body determines what happens when it is simulated."""

    MO_SYS_INVALID = 0
    MO_SYS_DYNAMIC = 1
    MO_SYS_SPHERE_INERTIA = 2
    MO_SYS_SPHERE_STABILIZED = 3
    MO_SYS_BOX_INERTIA = 4
    MO_SYS_BOX_STABILIZED = 5
    MO_SYS_KEYFRAMED = 6
    MO_SYS_FIXED = 7
    MO_SYS_THIN_BOX = 8
    MO_SYS_CHARACTER = 9


class hkQualityType(IntEnum):
    """hkpCollidableQualityType. Describes the priority and quality of collisions for a body,
            e.g. you may expect critical game play objects to have solid high-priority collisions so that they never sink into ground,
            or may allow penetrations for visual debris objects.
        Notes:
            - Fixed and keyframed objects cannot interact with each other.
            - Debris can interpenetrate but still responds to Bullet hits.
            - Critical objects are forced to not interpenetrate.
            - Moving objects can interpenetrate slightly with other Moving or Debris objects but nothing else."""

    MO_QUAL_INVALID = 0
    MO_QUAL_FIXED = 1
    MO_QUAL_KEYFRAMED = 2
    MO_QUAL_DEBRIS = 3
    MO_QUAL_MOVING = 4
    MO_QUAL_CRITICAL = 5
    MO_QUAL_BULLET = 6
    MO_QUAL_USER = 7
    MO_QUAL_CHARACTER = 8
    MO_QUAL_KEYFRAMED_REPORT = 9


class hkResponseType(IntEnum):
    """hkpMaterial::ResponseType"""

    RESPONSE_INVALID = 0
    RESPONSE_SIMPLE_CONTACT = 1
    RESPONSE_REPORTING = 2
    RESPONSE_NONE = 3


class hkSolverDeactivation(IntEnum):
    """hkpRigidBodyCinfo::SolverDeactivation.
        A list of possible solver deactivation settings. This value defines how aggressively the solver deactivates objects.
        Note: Solver deactivation does not save CPU, but reduces creeping of movable objects in a pile quite dramatically."""

    SOLVER_DEACTIVATION_INVALID = 0
    SOLVER_DEACTIVATION_OFF = 1
    SOLVER_DEACTIVATION_LOW = 2
    SOLVER_DEACTIVATION_MEDIUM = 3
    SOLVER_DEACTIVATION_HIGH = 4
    SOLVER_DEACTIVATION_MAX = 5


class hkWeldingType(IntEnum):
    """hkpWeldingUtility::WeldingType"""

    ANTICLOCKWISE = 0


class AccumFlags(IntFlag):
    """Describes the options for the accum root on NiControllerSequence."""

    ACCUM_X_TRANS = 1 << 0
    ACCUM_Y_TRANS = 1 << 1
    ACCUM_Z_TRANS = 1 << 2
    ACCUM_X_ROT = 1 << 3
    ACCUM_Y_ROT = 1 << 4
    ACCUM_Z_ROT = 1 << 5
    ACCUM_X_FRONT = 1 << 6
    ACCUM_Y_FRONT = 1 << 7
    ACCUM_Z_FRONT = 1 << 8
    ACCUM_NEG_FRONT = 1 << 9


class AspectFlags(IntFlag):
    Velocity_Orientation = 1 << 0
    Initial_Rotation_from_Velocity = 1 << 1
    Speed_to_Aspect_Enabled = 1 << 8


class BSPartFlag(IntFlag):
    """Editor flags for the Body Partitions."""

    PF_EDITOR_VISIBLE = 1 << 0
    PF_START_NET_BONESET = 1 << 8


class BSShaderFlags(IntFlag):
    """Shader Property Flags"""

    Specular = 1 << 0
    Skinned = 1 << 1
    LowDetail = 1 << 2
    Vertex_Alpha = 1 << 3
    Unknown_1 = 1 << 4
    Single_Pass = 1 << 5
    Empty = 1 << 6
    Environment_Mapping = 1 << 7
    Alpha_Texture = 1 << 8
    Unknown_2 = 1 << 9
    FaceGen = 1 << 10
    Parallax_Shader_Index_15 = 1 << 11
    Unknown_3 = 1 << 12
    Non_Projective_Shadows = 1 << 13
    Unknown_4 = 1 << 14
    Refraction = 1 << 15
    Fire_Refraction = 1 << 16
    Eye_Environment_Mapping = 1 << 17
    Hair = 1 << 18
    Dynamic_Alpha = 1 << 19
    Localmap_Hide_Secret = 1 << 20
    Window_Environment_Mapping = 1 << 21
    Tree_Billboard = 1 << 22
    Shadow_Frustum = 1 << 23
    Multiple_Textures = 1 << 24
    Remappable_Textures = 1 << 25
    Decal_Single_Pass = 1 << 26
    Dynamic_Decal_Single_Pass = 1 << 27
    Parallax_Occulsion = 1 << 28
    External_Emittance = 1 << 29
    Shadow_Map = 1 << 30
    ZBuffer_Test = 1 << 31


class BSShaderFlags2(IntFlag):
    """Shader Property Flags 2"""

    ZBuffer_Write = 1 << 0
    LOD_Landscape = 1 << 1
    LOD_Building = 1 << 2
    No_Fade = 1 << 3
    Refraction_Tint = 1 << 4
    Vertex_Colors = 1 << 5
    Unknown1 = 1 << 6
    First_Light_is_Point_Light = 1 << 7
    Second_Light = 1 << 8
    Third_Light = 1 << 9
    Vertex_Lighting = 1 << 10
    Uniform_Scale = 1 << 11
    Fit_Slope = 1 << 12
    Billboard_and_Envmap_Light_Fade = 1 << 13
    No_LOD_Land_Blend = 1 << 14
    Envmap_Light_Fade = 1 << 15
    Wireframe = 1 << 16
    VATS_Selection = 1 << 17
    Show_in_Local_Map = 1 << 18
    Premult_Alpha = 1 << 19
    Skip_Normal_Maps = 1 << 20
    Alpha_Decal = 1 << 21
    No_Transparecny_Multisampling = 1 << 22
    Unknown2 = 1 << 23
    Unknown3 = 1 << 24
    Unknown4 = 1 << 25
    Unknown5 = 1 << 26
    Unknown6 = 1 << 27
    Unknown7 = 1 << 28
    Unknown8 = 1 << 29
    Unknown9 = 1 << 30
    Unknown10 = 1 << 31


class BSValueNodeFlags(IntFlag):
    """Flags for BSValueNode."""

    BillboardWorldZ = 1 << 0
    UsePlayerAdjust = 1 << 1


class Fallout4ShaderPropertyFlags1(IntFlag):
    """Fallout 4 Shader Property Flags 1"""

    Specular = 1 << 0
    Skinned = 1 << 1
    Temp_Refraction = 1 << 2
    Vertex_Alpha = 1 << 3
    GreyscaleToPalette_Color = 1 << 4
    GreyscaleToPalette_Alpha = 1 << 5
    Use_Falloff = 1 << 6
    Environment_Mapping = 1 << 7
    RGB_Falloff = 1 << 8
    Cast_Shadows = 1 << 9
    Face = 1 << 10
    UI_Mask_Rects = 1 << 11
    Model_Space_Normals = 1 << 12
    Non_Projective_Shadows = 1 << 13
    Landscape = 1 << 14
    Refraction = 1 << 15
    Fire_Refraction = 1 << 16
    Eye_Environment_Mapping = 1 << 17
    Hair = 1 << 18
    Screendoor_Alpha_Fade = 1 << 19
    Localmap_Hide_Secret = 1 << 20
    Skin_Tint = 1 << 21
    Own_Emit = 1 << 22
    Projected_UV = 1 << 23
    Multiple_Textures = 1 << 24
    Tessellate = 1 << 25
    Decal = 1 << 26
    Dynamic_Decal = 1 << 27
    Character_Lighting = 1 << 28
    External_Emittance = 1 << 29
    Soft_Effect = 1 << 30
    ZBuffer_Test = 1 << 31


class Fallout4ShaderPropertyFlags2(IntFlag):
    """Fallout 4 Shader Property Flags 2"""

    ZBuffer_Write = 1 << 0
    LOD_Landscape = 1 << 1
    LOD_Objects = 1 << 2
    No_Fade = 1 << 3
    Double_Sided = 1 << 4
    Vertex_Colors = 1 << 5
    Glow_Map = 1 << 6
    Transform_Changed = 1 << 7
    Dismemberment_Meatcuff = 1 << 8
    Tint = 1 << 9
    Grass_Vertex_Lighting = 1 << 10
    Grass_Uniform_Scale = 1 << 11
    Grass_Fit_Slope = 1 << 12
    Grass_Billboard = 1 << 13
    No_LOD_Land_Blend = 1 << 14
    Dismemberment = 1 << 15
    Wireframe = 1 << 16
    Weapon_Blood = 1 << 17
    Hide_On_Local_Map = 1 << 18
    Premult_Alpha = 1 << 19
    VATS_Target = 1 << 20
    Anisotropic_Lighting = 1 << 21
    Skew_Specular_Alpha = 1 << 22
    Menu_Screen = 1 << 23
    Multi_Layer_Parallax = 1 << 24
    Alpha_Test = 1 << 25
    Gradient_Remap = 1 << 26
    VATS_Target_Draw_All = 1 << 27
    Pipboy_Screen = 1 << 28
    Tree_Anim = 1 << 29
    Effect_Lighting = 1 << 30
    Refraction_Writes_Depth = 1 << 31


class InterpBlendFlags(IntFlag):
    """Flags for NiBlendInterpolator"""

    Manager_Controlled = 1 << 0
    Use_Only_Highest_Weight = 1 << 1


class NiSwitchFlags(IntFlag):
    """Flags for NiSwitchNode."""

    UpdateOnlyActiveChild = 1 << 0
    UpdateControllers = 1 << 1


class SkyrimShaderPropertyFlags1(IntFlag):
    """Skyrim Shader Property Flags 1"""

    Specular = 1 << 0
    Skinned = 1 << 1
    Temp_Refraction = 1 << 2
    Vertex_Alpha = 1 << 3
    Greyscale_To_PaletteColor = 1 << 4
    Greyscale_To_PaletteAlpha = 1 << 5
    Use_Falloff = 1 << 6
    Environment_Mapping = 1 << 7
    Recieve_Shadows = 1 << 8
    Cast_Shadows = 1 << 9
    Facegen_Detail_Map = 1 << 10
    Parallax = 1 << 11
    Model_Space_Normals = 1 << 12
    Non_Projective_Shadows = 1 << 13
    Landscape = 1 << 14
    Refraction = 1 << 15
    Fire_Refraction = 1 << 16
    Eye_Environment_Mapping = 1 << 17
    Hair_Soft_Lighting = 1 << 18
    Screendoor_Alpha_Fade = 1 << 19
    Localmap_Hide_Secret = 1 << 20
    FaceGen_RGB_Tint = 1 << 21
    Own_Emit = 1 << 22
    Projected_UV = 1 << 23
    Multiple_Textures = 1 << 24
    Remappable_Textures = 1 << 25
    Decal = 1 << 26
    Dynamic_Decal = 1 << 27
    Parallax_Occlusion = 1 << 28
    External_Emittance = 1 << 29
    Soft_Effect = 1 << 30
    ZBuffer_Test = 1 << 31


class SkyrimShaderPropertyFlags2(IntFlag):
    """Skyrim Shader Property Flags 2"""

    ZBuffer_Write = 1 << 0
    LOD_Landscape = 1 << 1
    LOD_Objects = 1 << 2
    No_Fade = 1 << 3
    Double_Sided = 1 << 4
    Vertex_Colors = 1 << 5
    Glow_Map = 1 << 6
    Assume_Shadowmask = 1 << 7
    Packed_Tangent = 1 << 8
    Multi_Index_Snow = 1 << 9
    Vertex_Lighting = 1 << 10
    Uniform_Scale = 1 << 11
    Fit_Slope = 1 << 12
    Billboard = 1 << 13
    No_LOD_Land_Blend = 1 << 14
    EnvMap_Light_Fade = 1 << 15
    Wireframe = 1 << 16
    Weapon_Blood = 1 << 17
    Hide_On_Local_Map = 1 << 18
    Premult_Alpha = 1 << 19
    Cloud_LOD = 1 << 20
    Anisotropic_Lighting = 1 << 21
    No_Transparency_Multisampling = 1 << 22
    Unused01 = 1 << 23
    Multi_Layer_Parallax = 1 << 24
    Soft_Lighting = 1 << 25
    Rim_Lighting = 1 << 26
    Back_Lighting = 1 << 27
    Unused02 = 1 << 28
    Tree_Anim = 1 << 29
    Effect_Lighting = 1 << 30
    HD_LOD_Objects = 1 << 31


class VertexAttribute(IntFlag):
    """The bits of BSVertexDesc that describe the enabled vertex attributes."""

    Vertex = 1 << 0
    UVs = 1 << 1
    UVs_2 = 1 << 2
    Normals = 1 << 3
    Tangents = 1 << 4
    Vertex_Colors = 1 << 5
    Skinned = 1 << 6
    Land_Data = 1 << 7
    Eye_Data = 1 << 8
    Instance = 1 << 9
    Full_Precision = 1 << 10


class bhkCOFlags(IntFlag):
    """bhkNiCollisionObject flags.
        0x100 and 0x200 are only for bhkBlendCollisionObject"""

    ACTIVE = 1 << 0
    RESET_TRANS = 1 << 1
    NOTIFY = 1 << 2
    SET_LOCAL = 1 << 3
    DBG_DISPLAY = 1 << 4
    USE_VEL = 1 << 5
    RESET = 1 << 6
    SYNC_ON_UPDATE = 1 << 7
    BLEND_POS = 1 << 8
    ALWAYS_BLEND = 1 << 9
    ANIM_TARGETED = 1 << 10
    DISMEMBERED_LIMB = 1 << 11
