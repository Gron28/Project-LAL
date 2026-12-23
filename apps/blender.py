"""Runs one generated script on the current scene, then saves, reports and renders it."""
import functools
import inspect
import math
import os
import sys

import bmesh
import bpy
from mathutils import Color, Euler, Vector

DOCUMENT, PREVIEW = os.path.abspath(os.environ["LAL_DOCUMENT"]), os.path.abspath(os.environ["LAL_PREVIEW"])
if not bpy.data.filepath:
    bpy.ops.wm.read_factory_settings(use_empty=True)


COLORS = {"red": (0.8, 0.08, 0.08), "orange": (0.95, 0.5, 0.1), "yellow": (0.95, 0.8, 0.15), "green": (0.15, 0.6, 0.2),
          "turquoise": (0.15, 0.7, 0.7), "blue": (0.1, 0.3, 0.8), "purple": (0.5, 0.2, 0.7), "pink": (0.95, 0.55, 0.7),
          "brown": (0.45, 0.27, 0.14), "wood": (0.7, 0.48, 0.28), "beige": (0.88, 0.8, 0.65), "white": (0.95, 0.95, 0.95),
          "gray": (0.5, 0.5, 0.5), "grey": (0.5, 0.5, 0.5), "black": (0.05, 0.05, 0.05), "gold": (0.85, 0.65, 0.2),
          "silver": (0.75, 0.75, 0.78), "bronze": (0.6, 0.42, 0.22), "copper": (0.75, 0.42, 0.3), "cream": (0.96, 0.92, 0.8),
          "tan": (0.8, 0.67, 0.5), "navy": (0.06, 0.1, 0.35), "teal": (0.05, 0.5, 0.5), "cyan": (0.2, 0.8, 0.9),
          "violet": (0.55, 0.3, 0.8), "magenta": (0.8, 0.1, 0.55), "glass": (0.6, 0.8, 0.92)}


# What a thing is made of: metallic, roughness, transparency.
SUBSTANCES = {"wood": (0, 0.6, 0), "metal": (1, 0.35, 0), "glass": (0, 0.05, 0.6), "plastic": (0, 0.35, 0),
              "stone": (0, 0.9, 0), "fabric": (0, 1, 0), "leather": (0, 0.55, 0)}
USUAL = {"metal": "silver", "plastic": "white", "stone": "gray", "fabric": "beige", "leather": "brown"}


def look(color):
    """Three numbers from 0 to 1 and a substance or '', from numbers or words such as 'red', 'light blue' or 'dark red wood'."""
    if not isinstance(color, str):
        return tuple(color)[:3], ""
    words = [{"wooden": "wood", "golden": "gold", "metallic": "metal", "transparent": "glass", "clear": "glass"}.get(word, word) for word in color.lower().replace("_", " ").split()]
    substance = words[-1] if words and words[-1] in SUBSTANCES else ""
    base = [word for word in words if word in COLORS and (word != substance or words == [w for w in words if w in ("dark", "light", substance)])]
    base = base[0] if base else USUAL.get(substance, "")
    if not base or set(words) - {"dark", "light", base, substance}:
        raise ValueError(f"{color!r} is not a known colour. Use (r, g, b) from 0 to 1, or one of {', '.join(COLORS)}, with 'dark' or "
                         f"'light' before it and what it is made of after it if wanted: {', '.join(SUBSTANCES)}.")
    value = COLORS[base]
    for shade in [word for word in words if word in ("dark", "light")]:
        value = tuple(v * 0.55 if shade == "dark" else v + (1 - v) * 0.5 for v in value)
    return value, substance


def material(name, color, metallic=None, roughness=None, grain=None):
    """Colours are given as they should look on a screen; Blender calculates with linear light."""
    value, substance = look(color)
    usual = SUBSTANCES.get(substance, (0, 0.5, 0))
    item = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    item.use_nodes = True
    nodes, links = item.node_tree.nodes, item.node_tree.links
    shader = next(node for node in nodes if node.type == "BSDF_PRINCIPLED")
    value = (*Color(value).from_srgb_to_scene_linear(), 1)
    shader.inputs["Base Color"].default_value = item.diffuse_color = value
    shader.inputs["Metallic"].default_value = usual[0] if metallic is None else metallic
    shader.inputs["Roughness"].default_value = usual[1] if roughness is None else roughness
    shader.inputs["Transmission Weight" if "Transmission Weight" in shader.inputs else "Transmission"].default_value = usual[2]
    item["substance"] = substance
    if substance == "wood" and grain and not shader.inputs["Base Color"].links:
        # Streaks along the longest side of the part.
        place, noise, blend = (nodes.new(kind) for kind in ("ShaderNodeMapping", "ShaderNodeTexNoise", "ShaderNodeMixRGB"))
        place.inputs["Scale"].default_value = grain
        noise.inputs["Scale"].default_value, noise.inputs["Detail"].default_value = 1, 3
        blend.inputs["Color1"].default_value = (*[v * 0.5 for v in value[:3]], 1)
        blend.inputs["Color2"].default_value = (*[min(v * 1.35, 1) for v in value[:3]], 1)
        links.new(nodes.new("ShaderNodeNewGeometry").outputs["Position"], place.inputs["Vector"])
        links.new(place.outputs["Vector"], noise.inputs["Vector"])
        links.new(noise.outputs["Fac"], blend.inputs["Fac"])
        links.new(blend.outputs["Color"], shader.inputs["Base Color"])
    return item


def paint(obj, color, name=None, **more):
    if isinstance(obj, str) and _named(obj) is None:
        for part in parts(obj):
            paint(part, color, name, **more)
        return
    obj = _named(obj) if isinstance(obj, str) else obj
    value, substance = look(color)
    if not substance and isinstance(color, str) and obj.data.materials and obj.data.materials[0]:
        # A new colour does not change what a thing is made of.
        substance = obj.data.materials[0].get("substance", "")
        color = f"{color} {substance}".strip()
    obj.data.materials.clear()
    label = name or " ".join(["Color", *(f"{v:.2f}" for v in value), substance]).strip()
    if substance == "wood":
        bpy.context.view_layer.update()
        sizes = [high - low for low, high in extent(obj)]
        longest = max(range(3), key=lambda i: sizes[i])
        step = 2 ** round(math.log2(max(sizes[longest], 0.01)))
        more["grain"] = [(3 if i == longest else 30) / step for i in range(3)]
        label += f" {'xyz'[longest]}{step:g}"
    obj.data.materials.append(material(label, color, **more))
    return obj


made, attached, unplaced, _lines = {}, set(), set(), {}


def _own_name(name, obj):
    """Parts given one name in a loop, or in different places, are several parts; otherwise the newer one replaces."""
    frame, line = sys._getframe(1), None
    while frame:
        if frame.f_code.co_filename == os.environ["LAL_CODE"]:
            line = frame.f_lineno
        frame = frame.f_back
    names = [n for n in made if (n == name or n.startswith(name + " ") and n[len(name) + 1:].isdigit()) and n in bpy.data.objects]
    apart = all(any(a[1] <= b[0] or b[1] <= a[0] for a, b in zip(extent(obj), extent(bpy.data.objects[n]))) for n in names)
    if name in made and (_lines.get(name) == line or apart):
        return next(new for new in (f"{name} {i}" for i in range(2, 9999)) if new not in made)
    _lines[name] = line
    return name


SIDES = {"front": (1, -1), "back": (1, 1), "left": (0, -1), "right": (0, 1), "top": (2, 1), "bottom": (2, -1)}
_place = None


def _named(name):
    return bpy.data.objects.get(name) or next((o for o in bpy.data.objects if o.name.lower() == name.lower()), None)


def _host(name, on):
    base = _named(on) if isinstance(on, str) else on
    if base is None:
        raise ValueError(f"{name!r}: there is no object named {on!r} to put it on. Existing: {', '.join(bpy.data.objects.keys())}")
    return base


def _surface(base, spots, axis, outward):
    """How far the object reaches at these places, seen from outside; round and sloping objects reach less at their edges."""
    edge = extent(base)[axis][outward > 0]
    if base.type != "MESH":
        return edge
    inverse, normal = base.matrix_world.inverted(), Vector([outward if i == axis else 0 for i in range(3)])
    found = []
    for spot in spots:
        spot[axis] = edge
        hit, place, _, _ = base.ray_cast(inverse @ (Vector(spot) + normal * 0.01), (inverse.to_3x3() @ -normal).normalized())
        if hit:
            found.append((base.matrix_world @ place)[axis])
    return (min(found) if outward > 0 else max(found)) if found else edge


def _attach(obj, on, side="top", at="", shift=(0, 0, 0), x=None, y=None, bottom=None, outlined=False):
    """Moves a new part against one side of an existing one, in the middle or flush with the edges named by at."""
    base = _host(obj.name, on)
    words = at.lower().replace("-", " ").replace(",", " ").split()
    if side not in SIDES or set(words) - set(SIDES) - {"center", "centre", "middle"}:
        raise ValueError(f"side must be one of {', '.join(SIDES)}, and at must consist of those words, such as 'front left'; got {side!r}, {at!r}")
    axis, outward = SIDES[side]
    bpy.context.view_layer.update()
    host, own = extent(base), extent(obj)
    change = [(host[i][0] + host[i][1] - own[i][0] - own[i][1]) / 2 for i in range(3)]
    if outlined:
        # Corners were given as distances from the middle of the side, which says where the piece belongs.
        change = [(host[i][0] + host[i][1]) / 2 for i in range(3)]
    # A flat-sided part taller than what carries it rises from there instead of hanging below it.
    if axis != 2 and len(obj.data.vertices) <= 8 and own[2][1] - own[2][0] > host[2][1] - host[2][0]:
        words = ["bottom", *words]
    for word in words:
        if word in SIDES and SIDES[word][0] != axis:
            i, end = SIDES[word]
            change[i] = host[i][end > 0] - own[i][end > 0]
    for i, value in enumerate((x, y)):
        if value is not None and i != axis:
            change[i] = value - sum(own[i]) / 2
    if bottom is not None and axis != 2:
        change[2] = bottom - own[2][0]
    change = [value + extra if i != axis else 0 for i, (value, extra) in enumerate(zip(change, shift))]
    low, high = ([own[i][k] + change[i] for i in range(3)] for k in (0, 1))
    spots = [[a + (b - a) * part for a, b, part in zip(low, high, parts)] for parts in
             ((0.5, 0.5, 0.5), (0.1, 0.1, 0.1), (0.1, 0.9, 0.9), (0.9, 0.1, 0.1), (0.9, 0.9, 0.9), (0.1, 0.9, 0.1), (0.9, 0.1, 0.9))]
    edge, thick = _surface(base, spots, axis, outward), own[axis][1] - own[axis][0]
    middle = _surface(base, spots[:1], axis, outward)
    # Seated in a curved surface, but never sunk by more than half.
    edge = max(edge, middle - thick / 2) if outward > 0 else min(edge, middle + thick / 2)
    # A shift away from the surface would tear the part off, so only sinking it in is possible.
    change[axis] = edge - own[axis][outward < 0] + (min(shift[axis], 0) if outward > 0 else max(shift[axis], 0))
    obj.location = obj.location + Vector(change)


def _finish(name, color, rotation=None, bottom=None):
    """Turns the new shape about its centre (degrees), puts its underside at bottom, names and paints it."""
    obj = bpy.context.view_layer.objects.active
    if rotation is not None:
        obj.rotation_euler = [math.radians(angle) for angle in rotation]
        bpy.context.view_layer.update()
        obj.location.z += bottom - extent(obj)[2][0]
    if _place:
        _attach(obj, **_place)
        if _place.get("side", "top") == "top":
            # The same part put on the same spot again makes a pile.
            for _ in range(200):
                bpy.context.view_layer.update()
                own = extent(obj)
                if not any(all(abs(a - b) < 1e-4 for i in range(3) for a, b in zip(own[i], extent(bpy.data.objects[n])[i]))
                           for n in made if n != name and n in bpy.data.objects):
                    break
                obj.location.z += own[2][1] - own[2][0]
    bpy.context.view_layer.update()
    name = _own_name(name, obj)
    old = bpy.data.objects.get(name)
    if old is not None and old != obj:
        bpy.data.objects.remove(old)
    obj.name = name
    made[name] = None
    if _place:
        attached.add(name)
        base, side = _host(name, _place["on"]), _place.get("side", "top")
        axis = SIDES[side][0]
        host, own = ([high - low for low, high in extent(o)] for o in (base, obj))
        if axis != 2 and len(base.data.vertices) == 8 and own[axis] < 0.1 * max(host) and all(own[i] <= host[i] for i in range(3)):
            made[name] = (base.name, side)
            if not _place.get("at") and not any(_place.get("shift", ())) and not {"x", "y", "bottom"} & set(_place):
                unplaced.add(name)
    return paint(obj, color)


def box(name, x=0, y=0, bottom=0, width=None, depth=None, height=None, color=(0.8, 0.8, 0.8), rotation=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(x, y, 0))
    bpy.context.object.scale = (width, depth, height)
    return _finish(name, color, rotation, bottom)


def cylinder(name, x=0, y=0, bottom=0, radius=None, height=None, color=(0.8, 0.8, 0.8), rotation=(0, 0, 0)):
    bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=radius, depth=height, location=(x, y, 0))
    bpy.ops.object.shade_smooth()
    bpy.context.object.data.use_auto_smooth = True
    return _finish(name, color, rotation, bottom)


def cone(name, x=0, y=0, bottom=0, radius=None, height=None, color=(0.8, 0.8, 0.8), top_radius=0, rotation=(0, 0, 0)):
    bpy.ops.mesh.primitive_cone_add(vertices=48, radius1=radius, radius2=top_radius, depth=height, location=(x, y, 0))
    return _finish(name, color, rotation, bottom)


def sphere(name, x=0, y=0, bottom=0, radius=None, color=(0.8, 0.8, 0.8), scale=(1, 1, 1)):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=radius, location=(x, y, 0))
    bpy.ops.object.shade_smooth()
    bpy.context.object.scale = scale
    return _finish(name, color, (0, 0, 0), bottom)


def wedge(name, x=0, y=0, bottom=0, width=None, depth=None, height=None, color=(0.8, 0.8, 0.8), ridge="x"):
    """A triangular prism such as a pitched roof; its top edge runs along the x or y direction."""
    w, d, h = width / 2, depth / 2, height / 2
    if ridge == "x":
        points = [(-w, -d, -h), (w, -d, -h), (w, d, -h), (-w, d, -h), (-w, 0, h), (w, 0, h)]
        faces = [(0, 3, 2, 1), (0, 1, 5, 4), (2, 3, 4, 5), (0, 4, 3), (1, 2, 5)]
    else:
        points = [(-w, -d, -h), (w, -d, -h), (w, d, -h), (-w, d, -h), (0, -d, h), (0, d, h)]
        faces = [(0, 3, 2, 1), (1, 2, 5, 4), (3, 0, 4, 5), (0, 1, 4), (2, 3, 5)]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(points, [], faces)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    bpy.context.view_layer.objects.active = obj
    obj.location = (x, y, 0)
    return _finish(name, color, (0, 0, 0), bottom)


def _solid(name, lower, upper, color):
    """A closed shape between two outlines with the same number of corners."""
    count = len(lower)
    faces = [tuple(range(count))[::-1], tuple(range(count, 2 * count))]
    faces += [(i, (i + 1) % count, count + (i + 1) % count, count + i) for i in range(count)]
    middle = sum((Vector(p) for p in [*lower, *upper]), Vector()) / (2 * count)
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([Vector(p) - middle for p in [*lower, *upper]], [], faces)
    work = bmesh.new()
    work.from_mesh(mesh)
    bmesh.ops.remove_doubles(work, verts=work.verts, dist=1e-6)
    bmesh.ops.recalc_face_normals(work, faces=work.faces)
    work.to_mesh(mesh)
    work.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    bpy.context.view_layer.objects.active = obj
    obj.location = middle
    return _finish(name, color)


def _corners(name, points, length):
    points = [tuple(p) for p in points]
    if len(points) < 3 or any(len(p) != length for p in points):
        raise ValueError(f"{name!r} needs at least 3 corners, each with {length} numbers, in order around the edge; it got {points}")
    return points


def plate(name, points, thickness=0.03, color=(0.8, 0.8, 0.8)):
    """A flat piece of any outline, standing, lying or slanted; points are its corners (x, y, z) in order."""
    points = [Vector(p) for p in _corners(name, points, 3)]
    normal = sum(((a - points[0]).cross(b - points[0]) for a, b in zip(points[1:], points[2:])), Vector())
    if normal.length < 1e-9:
        raise ValueError(f"plate({name!r}): the corners lie on one line, so there is no surface")
    offset = normal.normalized() * thickness / 2
    return _solid(name, [p - offset for p in points], [p + offset for p in points], color)


def prism(name, outline, bottom=0, height=None, color=(0.8, 0.8, 0.8), bottom_scale=1, top_scale=1):
    """An upright shape with any outline seen from above; a scale below 1 makes that end narrower."""
    outline = _corners(name, outline, 2)
    x, y = (sum(p[i] for p in outline) / len(outline) for i in (0, 1))
    ring = lambda scale, z: [(x + (a - x) * max(scale, 1e-4), y + (b - y) * max(scale, 1e-4), z) for a, b in outline]
    return _solid(name, ring(bottom_scale, bottom), ring(top_scale, bottom + height), color)


def panel(name, on, side, across=0, bottom=None, width=None, height=None, color=(0.8, 0.8, 0.8), thickness=0.05):
    """A flat piece fixed to one side of an existing object and standing out from it."""
    if side not in SIDES:
        raise ValueError(f"panel({name!r}): side must be one of {', '.join(SIDES)}, not {side!r}")
    base = _host(name, on)
    bpy.context.view_layer.update()
    axis, outward = SIDES[side]
    low, high = zip(*extent(base))
    place = [(low[0] + high[0]) / 2, (low[1] + high[1]) / 2, (low[2] + high[2]) / 2 if bottom is None else bottom + height / 2]
    size = [width, width, height]
    size[axis] = thickness
    if axis == 2:
        size = [width, height, thickness]
    place[1 if axis == 0 else 0] += across
    place[axis] = high[axis] if outward > 0 else low[axis]
    normal = Vector([outward if i == axis else 0 for i in range(3)])
    # On a round or sloping object the surface is found by looking at it from outside.
    start, turn = Vector(place) + normal * 0.01, None
    inverse = base.matrix_world.inverted()
    if base.type == "MESH":
        hit, spot, facing, _ = base.ray_cast(inverse @ start, (inverse.to_3x3() @ -normal).normalized())
        if hit:
            place[axis] = (base.matrix_world @ spot)[axis]
            facing = (inverse.to_3x3().transposed() @ facing).normalized()
            if 0.05 < facing.angle(normal) < 1.2:
                turn = normal.rotation_difference(facing)
    place = Vector(place) + (turn @ normal if turn else normal) * thickness / 2
    obj = box(name, place.x, place.y, place.z - size[2] / 2, *size, color)
    if turn:
        obj.rotation_euler = turn.to_euler()
    else:
        made[obj.name] = (base.name, side)
    return obj


def rod(name, start, end, radius, color=(0.8, 0.8, 0.8), end_radius=None):
    """A round bar between two points (x, y, z); a different end_radius makes it taper."""
    start, end = Vector(start), Vector(end)
    bpy.ops.mesh.primitive_cone_add(vertices=32, radius1=radius, radius2=radius if end_radius is None else end_radius,
                                    depth=(end - start).length)
    bpy.context.object.location = (start + end) / 2
    bpy.context.object.rotation_euler = (end - start).to_track_quat("Z", "Y").to_euler()
    return _finish(name, color)


def extent(obj):
    corners = [obj.matrix_world @ Vector(corner) for corner in obj.bound_box]
    return [(min(c[i] for c in corners), max(c[i] for c in corners)) for i in range(3)]


def top_of(name):
    bpy.context.view_layer.update()
    return extent(bpy.data.objects[name])[2][1]


def parts(name):
    """Every part that belongs to an object, found by the word its parts have in common."""
    found = [o for o in bpy.data.objects if hasattr(o.data, "materials") and name.lower() in o.name.lower()]
    if not found:
        raise ValueError(f"No part has {name!r} in its name. Existing: {', '.join(bpy.data.objects.keys())}")
    return found


def clear():
    for obj in [o for o in bpy.data.objects if o.type not in {"CAMERA", "LIGHT"}]:
        bpy.data.objects.remove(obj)


TRIPLES, NAMES = {"color", "rotation", "scale", "start", "end", "shift"}, {"name", "on", "side", "at", "ridge", "points", "outline"}
PLACE = ("on", "side", "at", "shift")


def _complete(function, name, place, kwargs):
    """Fills in what attaching a part already says about it."""
    axis, outward = SIDES.get(place.get("side", "top"), (2, 1))
    if not isinstance(place.get("at", ""), str):
        place["shift"] = place.pop("at")
    if "across" in kwargs:
        shift = list(place.get("shift", (0, 0, 0)))
        shift[1 if axis == 0 else 0] += kwargs.pop("across")
        place["shift"] = shift
    if function is _box or function is _plate and "points" not in kwargs:
        # A flat detail is often given without its thickness.
        depth = ("width", "depth", "height")[axis]
        thin = kwargs.pop("thickness", None)
        if kwargs.get(depth) is None:
            host = extent(_host(name, place["on"]))
            kwargs[depth] = thin or min(0.05, 0.05 * max(high - low for low, high in host))
        sizes = [kwargs.get(key) for key in ("width", "depth", "height")]
        if axis == 0 and "rotation" not in kwargs and all(isinstance(v, (int, float)) for v in sizes) and sizes[1] < 0.5 * min(sizes[0], sizes[2]):
            # An upright sheet lies against the side; its width was meant along that side.
            kwargs["width"], kwargs["depth"] = sizes[1], sizes[0]
            print(f"ADJUSTED: {name} was turned to lie flat against the {place['side']}. Give rotation=(0,0,0) to let it stick out.")
    if function in (_cylinder, _cone) and axis != 2 and "rotation" not in kwargs:
        # Sticks, knobs, wheels and spikes point away from the side they are fixed to.
        kwargs["rotation"] = (0, 90 * outward, 0) if axis == 0 else (-90 * outward, 0, 0)


def checked(function):
    """Adds placing by attachment, and says which argument is wrong; Blender's own messages do not."""
    form = inspect.signature(function)
    sizes = [p.name for p in form.parameters.values() if p.default is None and p.name not in ("bottom", "end_radius")]
    extra = "" if function is _panel else ", on=..., side=..., at=..., shift=..."
    usage = f"{function.__name__}({', '.join(n if n == 'name' else n + '=...' for n in form.parameters)}{extra})"

    @functools.wraps(function)
    def call(*args, **kwargs):
        global _place
        name = args[0] if args else kwargs.get("name")
        if function is _panel and len(args) > 3:
            # Its four sizes are easily confused, and a wrong order still gives a picture.
            raise TypeError(f"panel({name!r}): write every value with its name, so that none can be confused: {usage}")
        place = {} if function is _panel else {key: kwargs.pop(key) for key in PLACE if key in kwargs}
        if place.get("on") is not None:
            _complete(function, name, place, kwargs)
            if function is _plate and "points" not in kwargs and len(args) < 2:
                return box(*args, **kwargs, **place)
        try:
            given = form.bind(*args, **kwargs).arguments
        except TypeError as error:
            raise TypeError(f"{function.__name__}({name!r}): {error}. Correct form: {usage}") from None
        missing = [key for key in sizes if given.get(key) is None or not isinstance(given[key], (list, tuple, str)) and given[key] <= 0]
        if missing:
            raise TypeError(f"{function.__name__}({name!r}): {', '.join(missing)} must be given and above 0. Correct form: {usage}")
        for key, value in {**given, **place}.items():
            if key in NAMES or value is None:
                continue
            triple = not isinstance(value, (int, float, str)) and hasattr(value, "__len__") and len(value) in (3, 4)
            if key == "color" and isinstance(value, str) or (triple if key in TRIPLES else isinstance(value, (int, float))):
                continue
            raise TypeError(f"{function.__name__}({name!r}): {key} must be {'three numbers' if key in TRIPLES else 'a number'} "
                            f"but is {value!r}. Correct form: {usage}")
        if place and "on" not in place:
            raise TypeError(f"{function.__name__}({name!r}): side, at and shift need on='name of an existing part'.")
        if (made or before) and not place and not _place and {"x", "y", "bottom"} <= set(form.parameters) and not {"x", "y", "bottom"} & set(given):
            # Without a place it would land inside the first part; what is built up usually goes on top.
            present = [bpy.data.objects[n] for n in {**before, **made} if n in bpy.data.objects and n != name and bpy.data.objects[n].type == "MESH"]
            if present:
                bpy.context.view_layer.update()
                place = {"on": max(present, key=lambda o: math.prod(b - a for a, b in extent(o)[:2])).name, "side": "top"}
                print(f"ADJUSTED: {name} was given no place and now lies on top of {place['on']}. Give on= and side= to choose another.")
        outer = _place
        _place = {**place, **{key: given[key] for key in ("x", "y", "bottom") if key in given},
                  "outlined": function in (_plate, _prism, _rod)} if place else None
        try:
            return function(*args, **kwargs)
        finally:
            _place = outer
    return call


_panel, _box, _plate, _cylinder, _cone, _prism, _rod = panel, box, plate, cylinder, cone, prism, rod
for _function in (box, cylinder, cone, sphere, wedge, panel, rod, plate, prism):
    globals()[_function.__name__] = checked(_function)

def fingerprint():
    """Everything a script normally changes, to notice one that changed nothing."""
    found = [(s.frame_end, s.camera and s.camera.name, s.world and s.world.name) for s in bpy.data.scenes]
    for o in bpy.data.objects:
        colors = [([list(n.inputs[0].default_value) for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"] if m.use_nodes else 0,
                   list(m.diffuse_color)) for m in getattr(o.data, "materials", None) or [] if m]
        found.append((o.name, [list(row) for row in o.matrix_world], len(o.modifiers), o.animation_data is not None, o.hide_render, colors,
                      len(getattr(o.data, "vertices", ())), getattr(o.data, "energy", 0), list(getattr(o.data, "color", ()))[:3]))
    return repr(found)


bpy.context.view_layer.update()
state = fingerprint()
before = {o.name: extent(o) for o in bpy.context.scene.objects}
with open(os.environ["LAL_CODE"]) as source:
    code = compile(source.read(), os.environ["LAL_CODE"], "exec")
# A copy, so that the script cannot replace names used below.
exec(code, dict(globals()))

scene = bpy.context.scene
bpy.context.view_layer.update()
idle = code.co_code != compile("", "", "exec").co_code and fingerprint() == state
solid = [o for o in scene.objects if o.type in {"MESH", "CURVE", "SURFACE", "META", "FONT"}]
reach = {o.name: extent(o) for o in solid}
size = max(math.dist(*zip(*[(min(r[i][0] for r in reach.values()), max(r[i][1] for r in reach.values())) for i in range(3)])),
           0.1) if solid else 1
tolerance = 0.005 * max(size, 0.2)
notes = []


def volume(name):
    return math.prod(max(high - low, 1e-6) for low, high in reach[name])


def shared(a, b, axis):
    """How far two parts overlap along an axis; negative is the gap between them."""
    return min(reach[a][axis][1], reach[b][axis][1]) - max(reach[a][axis][0], reach[b][axis][0])


def touching(a, b):
    return all(shared(a, b, axis) >= -tolerance for axis in range(3))


def move(names, axis, change, reason):
    for name in names:
        scene.objects[name].location[axis] += change
        reach[name][axis] = tuple(value + change for value in reach[name][axis])
    print(f"ADJUSTED: {', '.join(names)} moved {change:+.3f} in {'xyz'[axis]}: {reason}.")


def note(text, names, change=None, advice=""):
    if change:
        steps = "; ".join(f"o.location.{'xyz'[axis]} += {value:.3f}" for axis, value in enumerate(change) if value)
        advice = f"for o in [bpy.data.objects[n] for n in {list(names)}]: {steps}"
    notes.append((names, f"NOTE: {text} FIX: {advice}"))


def arrange_sides():
    """Pieces fixed to one side stay on it and stand beside each other; a piece on top of another stands out."""
    groups = {}
    for name, place in made.items():
        if place and name in reach and place[0] in reach:
            groups.setdefault(place, []).append(name)
    for (host, side), names in groups.items():
        axis, outward = SIDES[side]
        along, up = [i for i in range(3) if i != axis]
        wall = reach[host]

        def within(a, b):
            return all(reach[a][i][0] >= reach[b][i][0] - tolerance and reach[a][i][1] <= reach[b][i][1] + tolerance
                       for i in (along, up)) and volume(a) < volume(b)

        details = [n for n in names if n not in unplaced and any(within(n, other) for other in names if other != n)]
        main = [n for n in names if n not in details]
        riders = {name: [name] for name in main}
        for part in made:
            holders = [n for n in main if part in reach and part not in main and (
                made[part] and made[part][0] == n or within(part, n) and touching(part, n))]
            if holders:
                riders[min(holders, key=lambda n: (not (made[part] and made[part][0] == n), sum(
                    abs(sum(reach[n][i]) - sum(reach[part][i])) for i in (along, up))))].append(part)
        for name in main:
            for i in (along, up):
                (low, high), (first, last) = reach[name][i], wall[i]
                if high - low <= last - first + tolerance and low < last and high > first:
                    change = max(first - low, 0) or min(last - high, 0)
                    if abs(change) > tolerance:
                        move(riders[name], i, change, f"it reached past the edge of {host}")
        rows = []
        for name in sorted(main, key=lambda n: reach[n][up]):
            joined = [row for row in rows if any(shared(name, other, up) > tolerance for other in row)]
            rows = [row for row in rows if row not in joined] + [[name] + [n for row in joined for n in row]]
        for row in rows:
            if not any(shared(a, b, along) > tolerance and shared(a, b, up) > tolerance
                       for i, a in enumerate(row) for b in row[:i]):
                continue
            # Their middles tell whether they were meant beside or above each other.
            middles = {i: [sum(reach[n][i]) / 2 for n in row] for i in (along, up)}
            order = sorted((along, up), key=lambda i: min(middles[i]) - max(middles[i]))
            for i in order:
                row.sort(key=lambda n: sum(reach[n][i]))
                if unplaced.issuperset(row):
                    # Nothing says where they belong: the first in the middle, the others in turn on both sides.
                    first = [n for n in made if n in row]
                    row[:] = first[1::2][::-1] + first[0::2]
                lengths = [reach[n][i][1] - reach[n][i][0] for n in row]
                space = (wall[i][1] - wall[i][0] - sum(lengths)) / (len(row) + 1)
                if space >= tolerance:
                    break
            else:
                note(f"{', '.join(row)} overlap and are together too large for the {side} of {host}, which is "
                     f"{wall[along][1] - wall[along][0]:.2f} wide and {wall[up][1] - wall[up][0]:.2f} high.", row,
                     advice="make them again smaller, put some on another side, or use box if they do not belong on that surface.")
                continue
            position = wall[i][0]
            for name, length in zip(row, lengths):
                position += space
                change = position - reach[name][i][0]
                if abs(change) > 1e-4:
                    move(riders[name], i, change, f"pieces on the {side} of {host} overlapped")
                position += length
        for name in details:
            under = [n for n in names if n != name and within(name, n)]
            surface = max(reach[n][axis][1] * outward if outward > 0 else -reach[n][axis][0] for n in under)
            own = reach[name][axis][1] if outward > 0 else -reach[name][axis][0]
            if own < surface + tolerance:
                thick = min(reach[name][axis][1] - reach[name][axis][0], max(3 * tolerance, 0.01))
                move([name], axis, (surface + thick - own) * outward, f"it was hidden in {under[0]}")


def bodies():
    """Groups of parts that touch each other."""
    left, found = set(reach), []
    while left:
        group, edge = set(), [left.pop()]
        while edge:
            name = edge.pop()
            group.add(name)
            near = {other for other in left if touching(name, other)}
            left -= near
            edge += near
        found.append(group)
    return found


def distance(group, others):
    """The smallest gap between two groups, the two parts at it, and the move that closes it."""
    gap, part, near = min((math.hypot(*[max(-shared(a, b, i), 0) for i in range(3)]), a, b) for a in group for b in others)
    return gap, near, [0 if shared(part, near, i) >= 0 else
                       shared(part, near, i) * (1 if reach[part][i][0] > reach[near][i][1] else -1) for i in range(3)]


def settle():
    """Parts just above what should carry them are lowered onto it; other gaps are only reported."""
    for _ in range(6):
        ground = min(r[2][0] for r in reach.values())
        groups = bodies()
        standing = {n for group in groups if min(reach[n][2][0] for n in group) <= ground + tolerance for n in group}
        moved = False
        for group in [g for g in groups if not g & standing]:
            gap, near, change = distance(group, set(reach) - group)
            names = sorted(group)
            if gap > 0.25 * size:
                print(f"In the air: {', '.join(names)}, {gap:.2f} from {near}.")
            elif group <= set(made) and not change[0] and not change[1] and change[2] < 0:
                move(names, 2, change[2], f"it hung above {near}")
                moved = True
                break
            else:
                note(f"{', '.join(names)} hang in the air; the nearest part is {near}, {gap:.2f} away.", names, change)
        if not moved:
            return
        notes[:] = [item for item in notes if "hang in the air" not in item[1]]


def check_apart():
    """Whether things standing apart are one broken object or several objects, only the task can tell."""
    ground = min(r[2][0] for r in reach.values())
    groups = sorted(bodies(), key=lambda g: sum(volume(n) for n in g))
    # Many separate things are clearly meant as such.
    for group in groups[:-1] if len(groups) < 4 else []:
        gap, near, change = distance(group, set(reach) - group)
        # Something built up by attachment is complete in itself.
        if gap < 0.25 * size and not group & attached and min(reach[n][2][0] for n in group) <= ground + tolerance:
            names = sorted(group)
            note(f"{', '.join(names)} stand {gap:.2f} apart from {near}. If they are parts of the same object, join them; "
                 "if they are separate things, leave them.", names, change)


def check_balance():
    """What stands on the ground must be carried on all sides, or a leg or support is missing or misplaced."""
    ground = min(r[2][0] for r in reach.values())
    for group in bodies():
        feet = [n for n in group if reach[n][2][0] <= ground + tolerance]
        if not feet or len(group) == 1:
            continue
        weight = sum(volume(n) for n in group)
        for axis in (0, 1):
            centre = sum(volume(n) * sum(reach[n][axis]) / 2 for n in group) / weight
            low, high = min(reach[n][axis][0] for n in feet), max(reach[n][axis][1] for n in feet)
            across = max(reach[n][axis][1] for n in group) - min(reach[n][axis][0] for n in group)
            if not low - 0.05 * across <= centre <= high + 0.05 * across:
                note(f"It would fall over: only {', '.join(sorted(feet))} stand on the ground, at {'xy'[axis]} {low:.2f}..{high:.2f}, "
                     f"but the middle of the weight is at {'xy'[axis]} {centre:.2f}.", sorted(group),
                     advice="add the missing supports or move them under the outer parts.")
                break


def substance_of(name):
    return [(tuple(m.diffuse_color), m.get("substance", "")) for m in getattr(scene.objects[name].data, "materials", []) if m]


def check_hidden():
    order = sorted(reach, key=lambda n: (volume(n), n))
    boxes = {o.name for o in solid if o.type == "MESH" and len(o.data.vertices) == 8 and all(
        min(abs((o.matrix_world @ v.co)[i] - edge) for edge in reach[o.name][i]) < 1e-4 for v in o.data.vertices for i in range(3))}
    for name in order:
        for other in reach:
            if other == name or other not in boxes:
                continue
            if all(abs(a - b) < 1e-4 for i in range(3) for a, b in zip(reach[name][i], reach[other][i])):
                if name > other:
                    note(f"{name} and {other} are in exactly the same place.", [name], advice="remove one or give it its own place.")
            elif volume(other) > volume(name) and all(
                    reach[other][i][0] - 1e-4 <= reach[name][i][0] and reach[name][i][1] <= reach[other][i][1] + 1e-4
                    for i in range(3)):
                if substance_of(name) == substance_of(other):
                    break
                choices = [(abs(edge - sum(reach[name][i]) / 2), i, edge - sum(reach[name][i]) / 2)
                           for i in range(3) for edge in reach[other][i] if (i, edge) != (2, reach[other][2][0])]
                _, axis, change = min(choices)
                if all(reach[name][i][1] - reach[name][i][0] > 0.6 * (reach[other][i][1] - reach[other][i][0]) for i in (0, 1)):
                    # As wide as what hides it: it was meant to lie on top.
                    axis, change = 2, reach[other][2][1] - reach[name][2][0]
                note(f"{name} cannot be seen because it is inside {other}.", [name], [change if i == axis else 0 for i in range(3)])
                break
            elif name in boxes and order.index(other) > order.index(name) and all(shared(name, other, i) > 1e-3 for i in range(3)):
                # Two faces in one plane flicker; an invisibly small difference in size prevents that.
                for i in range(3):
                    if any(abs(a - b) < 1e-4 for a, b in zip(reach[name][i], reach[other][i])):
                        scene.objects[name].scale[i] *= 0.998


if 1 < len(solid) <= 150:
    if set(reach) <= set(made) and min(r[2][0] for r in reach.values()) < -tolerance:
        move(sorted(reach), 2, -min(r[2][0] for r in reach.values()), "the lowest part was below the ground")
    arrange_sides()
    settle()
    check_apart()
    check_balance()
    check_hidden()
    bpy.context.view_layer.update()

if scene.world is None:
    scene.world = bpy.data.worlds.new("World")
    scene.world.use_nodes = True
    scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.75, 0.82, 0.9, 1)
    scene.world.node_tree.nodes["Background"].inputs[1].default_value = 0.5
if solid:
    low, high = (Vector([pick(r[i][k] for r in reach.values()) for i in range(3)]) for k, pick in ((0, min), (1, max)))
    centre = (low + high) / 2
    # The automatic camera follows the scene until someone adds their own.
    if scene.camera is None or scene.camera.name == "LAL Camera":
        camera = scene.camera or bpy.data.objects.new("LAL Camera", bpy.data.cameras.new("LAL Camera"))
        if scene.camera is None:
            scene.collection.objects.link(camera)
            scene.camera = camera
        camera.location = centre + Vector((0.8, -1.3, 0.65)).normalized() * size * 1.9
        camera.rotation_euler = (centre - camera.location).to_track_quat("-Z", "Y").to_euler()
        camera.data.clip_end = max(1000, size * 10)
    if not any(o.type == "LIGHT" for o in scene.objects):
        sun = bpy.data.objects.new("LAL Sun", bpy.data.lights.new("LAL Sun", "SUN"))
        sun.data.energy = 3
        sun.data.angle = 0.1
        # From the front left, so that the front is lit and the visible right side is in shade.
        sun.rotation_euler = Vector((0.45, 0.75, -1)).to_track_quat("-Z", "Y").to_euler()
        scene.collection.objects.link(sun)

print("SCENE NOW CONTAINS:")
families = {}
for o in solid:
    used = [m for m in getattr(o.data, "materials", []) if m]
    color = " ".join(("(%.2f, %.2f, %.2f) " % tuple(Color(m.diffuse_color[:3]).from_scene_linear_to_srgb()) + m.get("substance", "")).strip()
                     for m in used) or "none"
    # Long lists are shortened by describing equal parts together.
    key = (o.name.rstrip("0123456789. "), color, *[round(b - a, 2) for a, b in reach[o.name]]) if len(solid) > 16 else o.name
    families.setdefault(key, (color, []))[1].append(o.name)
for color, names in families.values():
    (x0, x1), (y0, y1), (z0, z1) = [(min(reach[n][i][0] for n in names), max(reach[n][i][1] for n in names)) for i in range(3)]
    label = names[0] if len(names) == 1 else (", ".join(names) if len(names) < 7 else f"{names[0]} ... {names[-1]}") + (
        f" ({len(names)} equal parts, together)")
    print(f"- {label}: x {x0:.2f}..{x1:.2f}, y {y0:.2f}..{y1:.2f}, height {z0:.2f}..{z1:.2f}, color {color}")
objects = {}
for o in solid:
    objects.setdefault(o.name.split()[0].split(".")[0].split("_")[0], []).append(o.name)
several = {word: names for word, names in objects.items() if len(names) > 1}
if several:
    word = max(several, key=lambda key: len(several[key]))
    widest = max(several[word], key=lambda n: math.prod(reach[n][i][1] - reach[n][i][0] for i in (0, 1)))
    recolour = f"for part in parts({word!r}): paint(part, 'COLOUR')"
    print("OBJECTS OF SEVERAL PARTS: " + ", ".join(f"{key} ({len(names)} parts)" for key, names in several.items())
          + f". There is no single object {word!r}. To recolour all of it: {recolour}. To add a part: "
          f"cylinder('NAME', on={widest!r}, side='top', radius=..., height=..., color='COLOUR')")
print("Also: " + (", ".join(f"{o.name} ({o.type.lower()})" for o in scene.objects if o not in solid) or "nothing"))

# Only what this script changed is judged, and what was still wrong after the one before.
changed = {n for n, r in reach.items() if n not in before or any(abs(a - b) > 1e-4 for i in range(3) for a, b in zip(r[i], before[n][i]))}
relevant = changed | set(scene.get("lal_noted", "").split("\n"))
notes = [(names, text) for names, text in notes if relevant & set(names)]
scene["lal_noted"] = "\n".join(name for names, _ in notes for name in names)
if idle:
    print("NOTE: This script changed nothing. FIX: use the names listed above exactly as they are, and make every change the task asks for, "
          "without conditions that skip it.")
for _, text in notes[:8]:
    print(text)

bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=DOCUMENT)
if solid:
    # Rendered from memory after saving, so the owner's scene and render settings stay as they were.
    if scene.camera.name == "LAL Camera" and high.z - low.z > 0.02 * size:
        bpy.ops.mesh.primitive_plane_add(size=size * 200, location=(centre.x, centre.y, low.z - 0.001 * size))
        paint(bpy.context.object, (0.82, 0.82, 0.8), name="LAL Floor", roughness=1)
    scene.render.engine = "CYCLES"
    scene.view_settings.view_transform = "Standard"
    scene.cycles.samples, scene.cycles.use_denoising = 32, False
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = 640, 480, 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = PREVIEW
    bpy.ops.render.render(write_still=True)
