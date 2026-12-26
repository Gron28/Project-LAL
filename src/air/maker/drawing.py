"""Charts and drawings in the language that Word, Excel and PowerPoint share (DrawingML).

A chart keeps its numbers, so that the owner can change it there. A diagram or a sketch becomes shapes that can be moved and coloured, and needs no
other program to become a picture first.
"""
from __future__ import annotations

from ..canvas import scene, svg
from ..canvas.blocks import Chart
from ..canvas.charts import CLOSE, Names
from ..canvas.paper import FAINT, HAIR, INK, SERIES, SOFT, Ruler
from ..canvas.svg import clean

EMU = 9525                      # of these make one pixel
MAIN = "http://schemas.openxmlformats.org/drawingml/2006/main"
A = f'xmlns:a="{MAIN}"'
R = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
CHART = "http://schemas.openxmlformats.org/drawingml/2006/chart"
FONT = "Calibri"                # Linux has one of the same widths
NOTHING = "<c:spPr><a:noFill/><a:ln><a:noFill/></a:ln></c:spPr>"
BARS = ("bar", "horizontal bar")


def fill(color):
    """Colours are #rrggbb or #rrggbbaa."""
    if not color:
        return "<a:noFill/>"
    clear = f'<a:alpha val="{round(int(color[7:9], 16) / 255 * 100000)}"/>' if len(color) == 9 else ""
    return f'<a:solidFill><a:srgbClr val="{color[1:7].upper()}">{clear}</a:srgbClr></a:solidFill>'


def line(color, width=1.0, dash=False):
    if not color:
        return "<a:ln><a:noFill/></a:ln>"
    return f'<a:ln w="{round(width * EMU)}" cap="rnd">{fill(color)}' + ('<a:prstDash val="dash"/>' if dash else "") + "<a:round/></a:ln>"


# Charts --------------------------------------------------------------------------------------------------------------------------------


def kind_of(chart):
    """The kind in which this chart can be read: the same rules as for a drawing on the screen."""
    kind, values = chart.kind, [value for _, row in chart.series for value in row if value is not None]
    if kind == "pie" and (len(chart.names) > 6 or len(chart.series) > 1 or min(values) < 0 or not sum(values) or None in chart.series[0][1]):
        kind = "horizontal bar"
    if kind in ("bar", "line") and not Names(chart, Ruler(svg.measure), 600).fits:
        kind = "horizontal bar"
    return kind


def height_of(chart, width):
    """How tall a chart should be at this width, in the same measure."""
    if kind_of(chart) != "horizontal bar":
        return round(width * 0.5)
    return round(width * min(1.1, max(0.3, 0.1 + 0.02 * len(chart.names) * (1 + len(chart.series)))))


def format_of(chart):
    """How numbers are written in it, with as many decimals as they need and a sign such as € beside them."""
    values = [value for _, row in chart.series for value in row if value is not None]
    digits = next((digits for digits in range(2) if all(abs(value - round(value, digits)) < 1e-9 for value in values)), 2)
    form = "#,##0" + ("." + "0" * digits if digits else "")
    if chart.unit not in CLOSE:
        return form
    if chart.unit[-1] in "$£¥":
        return f'"{chart.unit}"{form}'
    return f'{form}"{chart.unit if chart.unit == "%" else " " + chart.unit}"'


def looks(size, color=INK, bold=False):
    """How the words of a chart look."""
    return (f'<c:txPr><a:bodyPr/><a:lstStyle/><a:p><a:pPr><a:defRPr sz="{round(size * 100)}" b="{int(bold)}">{fill(color)}'
            f'<a:latin typeface="{FONT}"/></a:defRPr></a:pPr><a:endParaRPr lang="en-US"/></a:p></c:txPr>')


def heading(text, size, color=INK, bold=True):
    look = f'sz="{round(size * 100)}" b="{int(bold)}"'
    return (f"<c:title><c:tx><c:rich><a:bodyPr/><a:lstStyle/><a:p><a:pPr><a:defRPr {look}/></a:pPr>"
            f'<a:r><a:rPr lang="en-US" {look}>{fill(color)}<a:latin typeface="{FONT}"/></a:rPr><a:t>{clean(text)}</a:t></a:r></a:p></c:rich></c:tx>'
            '<c:overlay val="0"/></c:title>')


def cached(place, values, form=""):
    """The cells a chart reads, and what stood in them when it was made. Numbers have a form."""
    kind = "num" if form else "str"
    texts = [None if value is None else f"{value:.15g}" if form else str(value) for value in values]
    points = "".join(f'<c:pt idx="{i}"><c:v>{clean(text)}</c:v></c:pt>' for i, text in enumerate(texts) if text is not None)
    return (f"<c:{kind}Ref><c:f>{clean(place)}</c:f><c:{kind}Cache>" + (f"<c:formatCode>{clean(form)}</c:formatCode>" if form else "")
            + f'<c:ptCount val="{len(values)}"/>{points}</c:{kind}Cache></c:{kind}Ref>')


def shows(*what):
    """Which of its data stand beside a point."""
    names = ("LegendKey", "Val", "CatName", "SerName", "Percent", "BubbleSize")
    return "".join(f'<c:show{name} val="{int(name in what)}"/>' for name in names)


def labels(size, form="", percent=False):
    number = f'<c:numFmt formatCode="{clean(form)}" sourceLinked="0"/>' if form else ""
    what = shows("CatName", "Percent") + "<c:separator>\n</c:separator>" if percent else shows("Val")
    return f'<c:dLbls>{number}{NOTHING}{looks(size)}<c:dLblPos val="outEnd"/>{what}</c:dLbls>'


def tagged(tags, size):
    """What each dot is, beside it."""
    if not tags:
        return ""
    look = f'<a:rPr lang="en-US" sz="{round(size * 100)}">{fill(INK)}</a:rPr>'
    each = "".join(f'<c:dLbl><c:idx val="{i}"/><c:tx><c:rich><a:bodyPr/><a:lstStyle/><a:p><a:r>{look}<a:t>{clean(tag)}</a:t></a:r></a:p></c:rich>'
                   f'</c:tx><c:dLblPos val="r"/>{shows("Val")}</c:dLbl>' for i, tag in enumerate(tags) if tag)
    return f"<c:dLbls>{each}{NOTHING}{shows()}</c:dLbls>"


def axis(kind, place, size, form="", title="", grid=False, hidden=False, turned=False, low=None, between="between", days=False):
    """One axis. The one with the names is 101 and the other 102, and each says where it crosses the other."""
    number = 101 if kind == "catAx" or place == "b" and between == "midCat" else 102
    end = ('<c:auto val="0"/><c:lblAlgn val="ctr"/><c:lblOffset val="100"/><c:noMultiLvlLbl val="0"/>' if kind == "catAx"
           else f'<c:crossBetween val="{between}"/>')
    return (f'<c:{kind}><c:axId val="{number}"/><c:scaling><c:orientation val="{"maxMin" if turned and kind == "catAx" else "minMax"}"/>'
            + (f'<c:min val="{low}"/>' if low is not None else "") + f'</c:scaling><c:delete val="{int(hidden)}"/><c:axPos val="{place}"/>'
            + (f"<c:majorGridlines><c:spPr>{line(HAIR, 0.75)}</c:spPr></c:majorGridlines>" if grid else "")
            + (heading(title, size, SOFT, False) if title else "") + f'<c:numFmt formatCode="{clean(form or "General")}" sourceLinked="{int(days)}"/>'
            f'<c:majorTickMark val="none"/><c:minorTickMark val="none"/><c:tickLblPos val="low"/>'
            f'<c:spPr>{line(FAINT if kind == "catAx" else "")}</c:spPr>{looks(size, SOFT)}<c:crossAx val="{203 - number}"/>'
            f'<c:crosses val="{"max" if turned and kind == "valAx" else "autoZero"}"/>{end}</c:{kind}>')


def _series(chart, kind, names, places, size, form, days, few):
    """The rows of numbers. `days` are the names as days, when they are such."""
    texts, count = [f"{name:g}" if isinstance(name, float) else str(name) for name in chart.names], len(chart.names)
    across = f"<c:cat>{cached(names, days, 'm/d/yyyy') if days else cached(names, texts)}</c:cat>"
    for i, ((name, values), (name_at, values_at)) in enumerate(zip(chart.series, places)):
        color, numbers = SERIES[i % len(SERIES)], cached(values_at, values, form)
        dot = f'<c:symbol val="circle"/><c:size val="{7 if kind == "dots" else 6}"/><c:spPr>{fill(color)}{line("#ffffff", 0.75)}</c:spPr>'
        yield f'<c:ser><c:idx val="{i}"/><c:order val="{i}"/><c:tx>{cached(name_at, [name or chart.title or " "])}</c:tx>'
        if kind == "pie":
            for k in range(count):
                yield f'<c:dPt><c:idx val="{k}"/><c:bubble3D val="0"/><c:spPr>{fill(SERIES[k % len(SERIES)])}{line("#ffffff", 1.5)}</c:spPr></c:dPt>'
            yield labels(size, percent=True) + across + f"<c:val>{numbers}</c:val>"
        elif kind == "dots":
            yield (f'<c:spPr>{line("")}</c:spPr><c:marker>{dot}</c:marker>{tagged(chart.tags, size)}'
                   f'<c:xVal>{cached(names, chart.names, "General")}</c:xVal><c:yVal>{numbers}</c:yVal><c:smooth val="0"/>')
        elif kind == "line":
            dot = dot if count <= 14 else '<c:symbol val="none"/>'
            yield f'<c:spPr>{line(color, 2.25)}</c:spPr><c:marker>{dot}</c:marker>{across}<c:val>{numbers}</c:val><c:smooth val="0"/>'
        else:
            yield f'<c:spPr>{fill(color)}</c:spPr><c:invertIfNegative val="0"/>{labels(size, form) if few else ""}{across}<c:val>{numbers}</c:val>'
        yield "</c:ser>"


def _plot(chart, kind, inside, size, form, days, few):
    """The kind of the chart with its axes."""
    lowest, ids = min(value for _, values in chart.series for value in values if value is not None), '<c:axId val="101"/><c:axId val="102"/>'
    many, day = len(chart.series), "m/d/yyyy" if days else ""
    if kind == "pie":
        return f'<c:pieChart><c:varyColors val="1"/>{inside}<c:firstSliceAng val="0"/></c:pieChart>'
    if kind == "dots":
        return (f'<c:scatterChart><c:scatterStyle val="lineMarker"/><c:varyColors val="0"/>{inside}{ids}</c:scatterChart>'
                + axis("valAx", "b", size, title=chart.along, grid=True, between="midCat")
                + axis("valAx", "l", size, form, chart.series[0][0] if many == 1 else "", grid=True, between="midCat"))
    if kind == "line":
        return (f'<c:lineChart><c:grouping val="standard"/><c:varyColors val="0"/>{inside}<c:marker val="1"/>{ids}</c:lineChart>'
                + axis("catAx", "b", size, day, days=bool(days)) + axis("valAx", "l", size, form, grid=True))
    lying = kind == "horizontal bar"
    return (f'<c:barChart><c:barDir val="{"bar" if lying else "col"}"/><c:grouping val="clustered"/><c:varyColors val="0"/>{inside}'
            f'<c:gapWidth val="{60 if many == 1 else 80}"/>{ids}</c:barChart>'
            + axis("catAx", "l" if lying else "b", size, day, turned=lying, days=bool(days))
            + axis("valAx", "b" if lying else "l", size, form, grid=not few, hidden=few, turned=lying, low=0 if lowest >= 0 else None))


def chart_part(chart, names, places, size=10.0, workbook="", days=None):
    """The XML of a chart. `names` is where the names stand, such as Sheet1!$A$2:$A$9, and `places` holds where the name and the numbers of each
    series stand. `workbook` is the relationship to a workbook that has them, for a chart that does not stand in one itself. `days` are the names
    as numbers, when they are days."""
    kind, form, many = kind_of(chart), format_of(chart), len(chart.series)
    few = many * len(chart.names) <= 14 and kind in BARS       # then every bar gets its number, and no axis is needed
    plot = _plot(chart, kind, "".join(_series(chart, kind, names, places, size, form, days, few)), size, form, days, few)
    title = chart.title + (f" ({chart.unit})" if chart.title and chart.unit and chart.unit not in CLOSE else "")
    legend = f'<c:legend><c:legendPos val="b"/><c:overlay val="0"/>{looks(size)}</c:legend>' if many > 1 else ""
    return (f'<c:chartSpace xmlns:c="{CHART}" {A} {R}><c:date1904 val="0"/><c:roundedCorners val="0"/><c:chart>'
            + (heading(title, size + 2) if title else "") + f'<c:autoTitleDeleted val="{int(not title)}"/>'
            f"<c:plotArea><c:layout/>{plot}<c:spPr><a:noFill/></c:spPr></c:plotArea>{legend}"
            f'<c:plotVisOnly val="1"/><c:dispBlanksAs val="gap"/></c:chart>{NOTHING}{looks(size)}'
            + (f'<c:externalData r:id="{workbook}"><c:autoUpdate val="0"/></c:externalData>' if workbook else "") + "</c:chartSpace>")


def add_chart(pack, owner, chart, size=10.0):
    """Puts a chart with a workbook of its numbers into a document or a presentation. Returns the relationship to it."""
    from .xlsx import chart_book
    folder, number = owner.partition("/")[0], sum("/charts/chart" in name for name in pack.parts) + 1
    name, book = f"{folder}/charts/chart{number}.xml", f"{folder}/embeddings/chart{number}.xlsx"
    data, names, places = chart_book(chart)
    pack.put(book, data)
    pack.put(name, chart_part(chart, names, places, size, pack.link(name, "package", book)), "drawingml.chart+xml")
    return pack.link(owner, "chart", name)


# Shapes --------------------------------------------------------------------------------------------------------------------------------


def shapes_of(block, width):
    """A diagram, a sketch or anything else as shapes, with its title: (shapes, (width, height))."""
    return scene.picture([block], svg.measure, width)


def said(block):
    """What a picture shows, for those who cannot see it."""
    if isinstance(block, Chart):
        values = ", ".join(f"{name}: {svg.number(value)}" for name, value in zip(block.names, block.series[0][1]) if value is not None)
        return f"{block.title} {values}".strip()[:400]
    return (getattr(block, "title", "") or scene.all_words(block))[:400]


def geometry(shape):
    """Where a shape is, and what it looks like: (x, y, width, height, XML), in EMU. For a text only where it is."""
    kind, px = shape["kind"], lambda value: round(value * EMU)
    if kind == "text":
        (wide, tall), = svg.measure([shape])
        left = shape["x"] - {"middle": wide / 2, "center": wide / 2, "right": wide}.get(shape.get("align"), 0) - 3
        return px(left), px(shape["y"]), px(wide + 6), px(tall), '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>' + fill("") + line("")
    look = fill(shape.get("fill")) + line(shape.get("line"), shape.get("width", 1), bool(shape.get("dash")))
    if kind != "path":
        radius = min(0.5, shape.get("r", 0) / max(1, min(shape["w"], shape["h"])))
        name = "ellipse" if kind == "oval" else "roundRect" if radius else "rect"
        guide = f'<a:avLst><a:gd name="adj" fmla="val {round(radius * 100000)}"/></a:avLst>' if name == "roundRect" else "<a:avLst/>"
        return px(shape["x"]), px(shape["y"]), px(shape["w"]), px(shape["h"]), f'<a:prstGeom prst="{name}">{guide}</a:prstGeom>{look}'
    points, closed = shape["points"], bool(shape.get("closed"))
    left, top = min(x for x, _ in points), min(y for _, y in points)
    wide, tall = max(1, px(max(x for x, _ in points) - left)), max(1, px(max(y for _, y in points) - top))
    at = lambda x, y: f'<a:pt x="{px(x - left)}" y="{px(y - top)}"/>'
    if shape.get("smooth") and len(points) > 2:
        count, steps = len(points), []
        near = (lambda i: points[i % count]) if closed else (lambda i: points[min(count - 1, max(0, i))])
        for i in range(count if closed else count - 1):
            (ax, ay), (bx, by), (cx, cy), (dx, dy) = near(i - 1), near(i), near(i + 1), near(i + 2)
            pull = at(bx + (cx - ax) / 6, by + (cy - ay) / 6) + at(cx - (dx - bx) / 6, cy - (dy - by) / 6)
            steps.append(f"<a:cubicBezTo>{pull}{at(cx, cy)}</a:cubicBezTo>")
    else:
        steps = [f"<a:lnTo>{at(x, y)}</a:lnTo>" for x, y in points[1:]]
    path = f"<a:moveTo>{at(*points[0])}</a:moveTo>{''.join(steps)}" + ("<a:close/>" if closed else "")
    return px(left), px(top), wide, tall, (
        '<a:custGeom><a:avLst/><a:gdLst/><a:ahLst/><a:cxnLst/><a:rect l="0" t="0" r="r" b="b"/><a:pathLst>'
        f'<a:path w="{wide}" h="{tall}"' + ("" if shape.get("fill") else ' fill="none"') + f">{path}</a:path></a:pathLst></a:custGeom>{look}")
