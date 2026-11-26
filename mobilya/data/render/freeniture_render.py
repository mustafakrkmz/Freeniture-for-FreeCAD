"""Run inside Blender (``blender -b --factory-startup -P freeniture_render.py -- scene.json``): build the scene a
Freeniture scene file describes and render it with Cycles. Nothing is decided here — the meshes, looks, lights, camera
and quality all come from the scene file (``mobilya.domain.render``); this script only builds them in Blender.

Progress goes to stdout as ``FRN <what> <done>/<all>`` lines (the renderer's own ``Sample n/m`` lines too), errors as
``FRN ERROR <text>``; the exit code is 0 only when the image was written.
"""
import json
import math
import os
import sys
import traceback

import bpy
import bmesh
from mathutils import Vector

MM = 0.001                      # the scene file is in mm, Blender works in metres


def say(*words) -> None:
    print("FRN", *words, flush=True)


def _set(owner, name: str, value) -> None:
    """Set an attribute when this Blender has it (names move between versions)."""
    try:
        setattr(owner, name, value)
    except (AttributeError, TypeError, ValueError):
        pass


def _input(node, *names):
    for name in names:
        if name in node.inputs:
            return node.inputs[name]
    return None


# ---------------------------------------------------------------------------------------------- looks
def kelvin(temperature: float) -> tuple:
    """An RGB colour for a colour temperature (K), as lamps are bought."""
    t = temperature / 100.0
    r = 255.0 if t <= 66 else 329.698727446 * ((t - 60) ** -0.1332047592)
    g = 99.4708025861 * math.log(t) - 161.1195681661 if t <= 66 else 288.1221695283 * ((t - 60) ** -0.0755148492)
    b = 255.0 if t >= 66 else (0.0 if t <= 19 else 138.5177312231 * math.log(t - 10) - 305.0447927307)
    return tuple(min(max(c, 0.0), 255.0) / 255.0 for c in (r, g, b)) + (1.0,)


def material(key: str, look: dict, textures: str):
    """A Principled material for a look: a colour or a texture, its roughness, metal, glass, coat or light."""
    mat = bpy.data.materials.new(f"frn_{key}")
    if bpy.app.version < (5, 0, 0):             # nodes are always on from Blender 5
        mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    out = next(n for n in nodes if n.type == "OUTPUT_MATERIAL")
    bsdf = next((n for n in nodes if n.type == "BSDF_PRINCIPLED"), None) or nodes.new("ShaderNodeBsdfPrincipled")
    kind = look.get("kind", "colour")
    if kind == "light":                         # an LED strip, a lamp: it gives light
        emission = nodes.new("ShaderNodeEmission")
        emission.inputs["Color"].default_value = kelvin(look.get("temperature", 3000))
        emission.inputs["Strength"].default_value = look.get("strength", 30.0)
        links.new(emission.outputs[0], out.inputs["Surface"])
        return mat
    bsdf.inputs["Base Color"].default_value = tuple(look.get("colour", (0.8, 0.8, 0.8))) + (1.0,)
    bsdf.inputs["Roughness"].default_value = look.get("roughness", 0.5)
    _input(bsdf, "Metallic").default_value = 1.0 if kind == "metal" else 0.0
    if look.get("texture"):
        path = os.path.join(textures, look["texture"])
        if os.path.exists(path):
            image = nodes.new("ShaderNodeTexImage")
            image.image = bpy.data.images.load(path, check_existing=True)
            links.new(image.outputs["Color"], bsdf.inputs["Base Color"])
            rough = look.get("roughness_texture")
            if rough and os.path.exists(os.path.join(textures, rough)):
                grey = nodes.new("ShaderNodeTexImage")
                grey.image = bpy.data.images.load(os.path.join(textures, rough), check_existing=True)
                _set(grey.image.colorspace_settings, "name", "Non-Color")
                links.new(grey.outputs["Color"], bsdf.inputs["Roughness"])
            tint = look.get("tint")
            if tint:                            # a texture made lighter or darker (a grey oak, a whitened ash)
                mix = nodes.new("ShaderNodeMix")
                _set(mix, "data_type", "RGBA")
                _set(mix, "blend_type", "MULTIPLY")
                mix.inputs[0].default_value = 1.0
                links.new(image.outputs["Color"], mix.inputs[6])
                mix.inputs[7].default_value = tuple(tint) + (1.0,)
                links.new(mix.outputs[2], bsdf.inputs["Base Color"])
    if kind == "glass":
        _input(bsdf, "Transmission Weight", "Transmission").default_value = 1.0
        _input(bsdf, "IOR").default_value = 1.5
    if look.get("coat"):                        # a lacquer: a clear coat over the colour
        coat = _input(bsdf, "Coat Weight", "Clearcoat")
        if coat is not None:
            coat.default_value = look["coat"]
        coat_rough = _input(bsdf, "Coat Roughness", "Clearcoat Roughness")
        if coat_rough is not None:
            coat_rough.default_value = 0.05
    if look.get("anisotropic"):                 # brushed metal
        aniso = _input(bsdf, "Anisotropic")
        if aniso is not None:
            aniso.default_value = look["anisotropic"]
    return mat


# ---------------------------------------------------------------------------------------------- meshes
def _box_axes(normal: Vector) -> list:
    k = max(range(3), key=lambda i: abs(normal[i]))
    return [Vector(v) for v in (((0, 1, 0), (0, 0, 1)), ((1, 0, 0), (0, 0, 1)), ((1, 0, 0), (0, 1, 0)))[k]]


def _vector(item: dict, name: str):
    return Vector(item[name]) if item.get(name) else None


def build(item: dict, materials: dict, sizes: dict, collection) -> None:
    """A part: its mesh (merged, flat faces), its looks — the face's, and on a board the edges' along its length and
    along its width — its texture running along the grain, its bevel."""
    points = item["vertices"]
    vertices = [(points[i] * MM, points[i + 1] * MM, points[i + 2] * MM) for i in range(0, len(points), 3)]
    tris = item["triangles"]
    faces = [(tris[i], tris[i + 1], tris[i + 2]) for i in range(0, len(tris), 3)]
    mesh = bpy.data.meshes.new(item["name"])
    mesh.from_pydata(vertices, [], faces)
    work = bmesh.new()
    work.from_mesh(mesh)
    bmesh.ops.remove_doubles(work, verts=work.verts, dist=0.05 * MM)
    bmesh.ops.dissolve_limit(work, angle_limit=math.radians(1.0), verts=work.verts, edges=work.edges)
    work.to_mesh(mesh)
    work.free()
    face = item.get("look", "white")
    edges = item.get("edges") or {}
    slots = [face] + [key for key in dict.fromkeys(edges.values()) if key != face]
    for key in slots:
        mesh.materials.append(materials[key])
    grain, across, side, length = (_vector(item, name) for name in ("grain", "across", "side", "length"))
    uv = mesh.uv_layers.new(name="UV")
    for poly in mesh.polygons:
        key, u_axis, v_axis = face, None, None
        if grain is not None and across is not None and side is not None:
            if abs(poly.normal.dot(across)) > 0.7:          # a face of the board: along its grain
                u_axis, v_axis = grain, side
            elif length is not None and edges:             # an edge: along the length or along the width
                along_length = abs(poly.normal.dot(length)) < 0.5
                key = edges.get("l" if along_length else "w", face)
                u_axis = length if along_length else across.cross(length).normalized()
                v_axis = across
        if u_axis is None:
            u_axis, v_axis = _box_axes(poly.normal)
        poly.material_index = slots.index(key)
        size = sizes.get(key, 1000.0) * MM
        for index in poly.loop_indices:
            p = mesh.vertices[mesh.loops[index].vertex_index].co
            uv.data[index].uv = (p.dot(u_axis) / size, p.dot(v_axis) / size)
    obj = bpy.data.objects.new(item["name"], mesh)
    collection.objects.link(obj)
    bevel = item.get("bevel", 0.0)
    if bevel:                                   # the board's sharp edges caught by the light, as in a photo
        modifier = obj.modifiers.new("bevel", "BEVEL")
        modifier.width = bevel * MM
        modifier.segments = 2
        _set(modifier, "limit_method", "ANGLE")
        _set(modifier, "angle_limit", math.radians(40))
        _set(modifier, "harden_normals", False)


# ---------------------------------------------------------------------------------------------- lights, world, camera
def _aim(obj, location, target) -> None:
    obj.location = Vector(location) * MM
    direction = Vector(target) * MM - obj.location
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def lights(entries: list, collection) -> None:
    for number, entry in enumerate(entries):
        kind = entry["type"].upper()
        data = bpy.data.lights.new(f"frn_light_{number}", kind)
        data.color = kelvin(entry.get("temperature", 5500))[:3]
        data.energy = entry.get("power", 100.0)
        if kind == "AREA":
            data.shape = "RECTANGLE"
            data.size = entry.get("size", 1000.0) * MM
            data.size_y = entry.get("size_y", entry.get("size", 1000.0)) * MM
        elif kind == "SUN":
            data.angle = math.radians(entry.get("angle", 1.0))
        elif kind == "POINT":
            data.shadow_soft_size = entry.get("radius", 50.0) * MM
        _set(data, "use_shadow", True)
        obj = bpy.data.objects.new(data.name, data)
        collection.objects.link(obj)
        _aim(obj, entry["location"], entry.get("target", (0.0, 0.0, 0.0)))


def world(entry: dict, hdri_dir: str) -> None:
    scene = bpy.context.scene
    scene.world = bpy.data.worlds.new("frn_world")
    if bpy.app.version < (5, 0, 0):
        scene.world.use_nodes = True
    nodes, links = scene.world.node_tree.nodes, scene.world.node_tree.links
    background = next(n for n in nodes if n.type == "BACKGROUND")
    background.inputs["Strength"].default_value = entry.get("strength", 1.0)
    kind = entry.get("type", "colour")
    if kind == "hdri" and os.path.exists(os.path.join(hdri_dir, entry.get("file", ""))):
        texture = nodes.new("ShaderNodeTexEnvironment")
        texture.image = bpy.data.images.load(os.path.join(hdri_dir, entry["file"]), check_existing=True)
        mapping, coords = nodes.new("ShaderNodeMapping"), nodes.new("ShaderNodeTexCoord")
        mapping.inputs["Rotation"].default_value[2] = math.radians(entry.get("rotation", 0.0))
        links.new(coords.outputs["Generated"], mapping.inputs["Vector"])
        links.new(mapping.outputs["Vector"], texture.inputs["Vector"])
        links.new(texture.outputs["Color"], background.inputs["Color"])
    elif kind == "sky":
        sky = nodes.new("ShaderNodeTexSky")
        for name in ("MULTIPLE_SCATTERING", "NISHITA", "HOSEK_WILKIE"):
            try:
                sky.sky_type = name
                break
            except TypeError:
                continue
        _set(sky, "sun_elevation", math.radians(entry.get("sun_elevation", 35.0)))
        _set(sky, "sun_rotation", math.radians(entry.get("sun_rotation", 30.0)))
        _set(sky, "sun_disc", False)
        links.new(sky.outputs["Color"], background.inputs["Color"])
    else:
        background.inputs["Color"].default_value = tuple(entry.get("colour", (0.05, 0.05, 0.05))) + (1.0,)


def camera(entry: dict, collection, number: int = 0):
    data = bpy.data.cameras.new(f"frn_camera_{number}")
    data.sensor_fit = "AUTO"
    data.angle = math.radians(entry.get("angle", 40.0))
    data.shift_x, data.shift_y = entry.get("shift_x", 0.0), entry.get("shift_y", 0.0)
    data.clip_start, data.clip_end = 0.01, 200.0
    obj = bpy.data.objects.new(data.name, data)
    collection.objects.link(obj)
    _aim(obj, entry["location"], entry["target"])
    return obj


# ---------------------------------------------------------------------------------------------- render settings
def device(choice: str) -> str:
    """Cycles on a GPU when one is there (OptiX, CUDA, HIP, oneAPI, Metal), else on the processor."""
    scene = bpy.context.scene
    scene.cycles.device = "CPU"
    if choice == "cpu":
        return "CPU"
    preferences = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA", "HIP", "ONEAPI", "METAL"):
        try:
            preferences.compute_device_type = kind
        except TypeError:
            continue
        try:
            preferences.refresh_devices()
        except AttributeError:
            preferences.get_devices()
        found = [d for d in preferences.devices if d.type == kind]
        if found:
            for d in preferences.devices:
                d.use = d.type == kind
            scene.cycles.device = "GPU"
            return f"GPU {kind}: " + ", ".join(d.name for d in found)
    return "CPU"


def settings(data: dict) -> None:
    scene = bpy.context.scene
    render, cycles = scene.render, scene.cycles
    render.engine = "CYCLES"
    render.resolution_x, render.resolution_y = data["width"], data["height"]
    render.resolution_percentage = 100
    render.film_transparent = False
    render.image_settings.file_format = "PNG"
    _set(render.image_settings, "color_mode", "RGB")
    cycles.samples = data["samples"]
    _set(cycles, "use_adaptive_sampling", True)
    _set(cycles, "adaptive_threshold", data.get("noise", 0.02))
    _set(cycles, "use_denoising", True)
    _set(cycles, "denoiser", "OPENIMAGEDENOISE")
    for name, value in (("max_bounces", 8), ("diffuse_bounces", 3), ("glossy_bounces", 4),
                        ("transmission_bounces", 8), ("transparent_max_bounces", 8), ("volume_bounces", 0),
                        ("sample_clamp_indirect", 10.0), ("caustics_reflective", False),
                        ("caustics_refractive", False), ("use_light_tree", True)):
        _set(cycles, name, value)
    view = scene.view_settings                  # true product colours: a decor stays its colour under the light
    for transform in ("Khronos PBR Neutral", "AgX", "Filmic"):
        try:
            view.view_transform = transform
            break
        except TypeError:
            continue
    looks = ("None",) if view.view_transform == "Khronos PBR Neutral" else (
        "AgX - Medium High Contrast", "Medium High Contrast", "None")
    for look in looks:
        try:
            view.look = look
            break
        except TypeError:
            continue
    view.exposure = data.get("exposure", 0.0)


SAMPLE = None                   # the last "Sample n/m" said (said once each)


def _stats(text, *_):
    """The renderer's own progress line, said as ``FRN SAMPLE n/m``."""
    global SAMPLE
    import re
    found = re.search(r"Sample (\d+)/(\d+)", str(text))
    if found and found.group(0) != SAMPLE:
        SAMPLE = found.group(0)
        say("SAMPLE", f"{found.group(1)}/{found.group(2)}")


def main() -> int:
    path = sys.argv[sys.argv.index("--") + 1]
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    collection = bpy.context.scene.collection
    say("STAGE scene")
    materials = {key: material(key, look, data["textures"]) for key, look in data["looks"].items()}
    sizes = {key: look.get("size", 1000.0) for key, look in data["looks"].items()}
    items = data["items"]
    for number, item in enumerate(items, 1):
        build(item, materials, sizes, collection)
        if number % 25 == 0 or number == len(items):
            say("BUILD", f"{number}/{len(items)}")
    lights(data.get("lights", []), collection)
    world(data.get("world", {}), data["hdri"])
    cameras = [camera(shot["camera"], collection, number) for number, shot in enumerate(data["shots"])]
    settings(data)
    say("DEVICE", device(data.get("device", "auto")))
    scene = bpy.context.scene
    scene.camera = cameras[0]
    if data.get("blend"):
        bpy.ops.wm.save_as_mainfile(filepath=data["blend"])
    bpy.app.handlers.render_stats.append(_stats)
    for number, (shot, obj) in enumerate(zip(data["shots"], cameras), 1):
        say("SHOT", f"{number}/{len(cameras)}")
        scene.camera = obj
        scene.render.filepath = shot["output"]
        bpy.ops.render.render(write_still=True)
        if not os.path.exists(shot["output"]):
            say("ERROR", "the image was not written")
            return 1
        say("DONE", shot["output"])
    return 0


if __name__ == "__main__":
    try:
        code = main()
    except Exception as exc:                    # said to Freeniture; the details stay in the log
        traceback.print_exc()
        say("ERROR", f"{type(exc).__name__}: {exc}")
        code = 1
    sys.stdout.flush()
    os._exit(code)
